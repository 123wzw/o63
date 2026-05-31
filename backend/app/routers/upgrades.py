from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
import uuid
from datetime import datetime, timezone

from app.database import get_db
from app.models import UpgradeTask, UpgradeTaskStatus, Gateway, GatewayStatus, Firmware, DiffPatch
from app.schemas import UpgradeTaskCreate, UpgradeTaskResponse
from app.mqtt_client import mqtt_manager

router = APIRouter(prefix="/api/upgrades", tags=["upgrades"])


@router.get("/tasks", response_model=List[UpgradeTaskResponse])
async def list_upgrade_tasks(
    status: Optional[UpgradeTaskStatus] = None,
    gateway_id: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeTask).order_by(UpgradeTask.created_at.desc())
    if status:
        stmt = stmt.where(UpgradeTask.status == status)
    if gateway_id:
        stmt = stmt.where(UpgradeTask.gateway_id == gateway_id)
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/tasks/{task_id}", response_model=UpgradeTaskResponse)
async def get_upgrade_task(task_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(UpgradeTask).where(UpgradeTask.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Upgrade task not found")
    return task


@router.post("/tasks", response_model=UpgradeTaskResponse, status_code=201)
async def create_upgrade_task(
    data: UpgradeTaskCreate, db: AsyncSession = Depends(get_db)
):
    gw_stmt = select(Gateway).where(Gateway.id == data.gateway_id)
    gw_result = await db.execute(gw_stmt)
    gateway = gw_result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    fw_stmt = select(Firmware).where(Firmware.id == data.target_firmware_id)
    fw_result = await db.execute(fw_stmt)
    firmware = fw_result.scalar_one_or_none()
    if not firmware:
        raise HTTPException(status_code=404, detail="Target firmware not found")

    if gateway.model != firmware.model:
        raise HTTPException(
            status_code=400,
            detail=f"Firmware model mismatch: gateway={gateway.model}, firmware={firmware.model}",
        )

    diff_patch_id = None
    if data.use_diff and gateway.firmware_version:
        patch_stmt = select(DiffPatch).where(
            DiffPatch.source_version == gateway.firmware_version,
            DiffPatch.target_version == firmware.version,
            DiffPatch.model == gateway.model,
        )
        patch_result = await db.execute(patch_stmt)
        patch = patch_result.scalar_one_or_none()
        if patch:
            diff_patch_id = patch.id

    task = UpgradeTask(
        id=str(uuid.uuid4()),
        gateway_id=data.gateway_id,
        target_firmware_id=data.target_firmware_id,
        diff_patch_id=diff_patch_id,
        status=UpgradeTaskStatus.PENDING,
        progress=0,
        scheduled_at=data.scheduled_at,
    )
    db.add(task)

    gateway.status = GatewayStatus.UPGRADING
    await db.flush()
    await db.refresh(task)

    upgrade_payload = {
        "task_id": task.id,
        "target_version": firmware.version,
        "firmware_url": f"/api/firmware/{firmware.id}/download",
        "checksum_sha256": firmware.checksum_sha256,
        "use_diff": diff_patch_id is not None,
    }
    if diff_patch_id:
        patch_stmt2 = select(DiffPatch).where(DiffPatch.id == diff_patch_id)
        patch_res = await db.execute(patch_stmt2)
        patch_obj = patch_res.scalar_one()
        upgrade_payload["patch_url"] = f"/api/firmware/diff/{patch_obj.id}/download"
        upgrade_payload["patch_checksum"] = patch_obj.checksum_md5

    await mqtt_manager.publish(
        f"gateway/{gateway.id}/upgrade",
        str(upgrade_payload),
    )

    return task


@router.post("/tasks/{task_id}/cancel")
async def cancel_upgrade_task(task_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(UpgradeTask).where(UpgradeTask.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Upgrade task not found")
    if task.status not in (UpgradeTaskStatus.PENDING, UpgradeTaskStatus.DOWNLOADING):
        raise HTTPException(status_code=400, detail="Task cannot be cancelled in current state")

    task.status = UpgradeTaskStatus.FAILED
    task.error_message = "Cancelled by user"
    task.completed_at = datetime.now(timezone.utc)

    gw_stmt = select(Gateway).where(Gateway.id == task.gateway_id)
    gw_result = await db.execute(gw_stmt)
    gateway = gw_result.scalar_one_or_none()
    if gateway:
        gateway.status = GatewayStatus.ONLINE
        await mqtt_manager.publish(
            f"gateway/{gateway.id}/upgrade/cancel",
            '{"task_id": "' + task_id + '"}',
        )

    await db.flush()
    return {"status": "cancelled"}


@router.post("/tasks/{task_id}/retry")
async def retry_upgrade_task(task_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(UpgradeTask).where(UpgradeTask.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Upgrade task not found")
    if task.status != UpgradeTaskStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only failed tasks can be retried")

    task.status = UpgradeTaskStatus.PENDING
    task.progress = 0
    task.error_message = None
    task.started_at = None
    task.completed_at = None
    await db.flush()
    return {"status": "retried"}


@router.get("/stats/dashboard")
async def upgrade_dashboard(db: AsyncSession = Depends(get_db)):
    total = await db.execute(select(func.count(UpgradeTask.id)))
    pending = await db.execute(
        select(func.count(UpgradeTask.id)).where(UpgradeTask.status == UpgradeTaskStatus.PENDING)
    )
    downloading = await db.execute(
        select(func.count(UpgradeTask.id)).where(UpgradeTask.status == UpgradeTaskStatus.DOWNLOADING)
    )
    installing = await db.execute(
        select(func.count(UpgradeTask.id)).where(UpgradeTask.status == UpgradeTaskStatus.INSTALLING)
    )
    success = await db.execute(
        select(func.count(UpgradeTask.id)).where(UpgradeTask.status == UpgradeTaskStatus.SUCCESS)
    )
    failed = await db.execute(
        select(func.count(UpgradeTask.id)).where(UpgradeTask.status == UpgradeTaskStatus.FAILED)
    )

    return {
        "total": total.scalar(),
        "pending": pending.scalar(),
        "downloading": downloading.scalar(),
        "installing": installing.scalar(),
        "success": success.scalar(),
        "failed": failed.scalar(),
        "success_rate": round(success.scalar() / max(total.scalar(), 1) * 100, 2),
    }
