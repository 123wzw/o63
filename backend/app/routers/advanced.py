from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from typing import List, Optional
import uuid
import json
from datetime import datetime, timezone
import difflib

from app.database import get_db
from app.models import (
    Gateway,
    ConfigHistory,
    UpgradeBatch,
    UpgradeBatchStatus,
    UpgradeTask,
    UpgradeTaskStatus,
    Firmware,
)
from app.schemas import (
    ConfigDiffResponse,
    UpgradeBatchCreate,
    UpgradeBatchResponse,
)
from app.mqtt_client import mqtt_manager

router = APIRouter(prefix="/api/advanced", tags=["advanced"])


@router.get("/config/diff/{history_id}", response_model=ConfigDiffResponse)
async def get_config_diff(
    history_id: str,
    compare_with: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ConfigHistory).where(ConfigHistory.id == history_id)
    result = await db.execute(stmt)
    history = result.scalar_one_or_none()
    if not history:
        raise HTTPException(status_code=404, detail="Config history not found")

    old_content = ""
    if compare_with:
        stmt_old = select(ConfigHistory).where(ConfigHistory.id == compare_with)
        old_result = await db.execute(stmt_old)
        old_history = old_result.scalar_one_or_none()
        if old_history:
            old_content = old_history.config_content
    elif history.rollback_content:
        old_content = history.rollback_content

    new_content = history.config_content

    diff_html = generate_diff_html(old_content, new_content)

    return ConfigDiffResponse(
        history_id=history_id,
        gateway_id=history.gateway_id,
        old_content=old_content,
        new_content=new_content,
        diff_html=diff_html,
    )


@router.get("/config/history/{gateway_id}/diff")
async def get_config_history_diff(
    gateway_id: str,
    limit: int = Query(10, ge=2, le=50),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ConfigHistory)
        .where(ConfigHistory.gateway_id == gateway_id)
        .order_by(ConfigHistory.applied_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    histories = result.scalars().all()

    diffs = []
    for i, hist in enumerate(histories[:-1]):
        next_hist = histories[i + 1]
        diffs.append(
            {
                "history_id": hist.id,
                "applied_at": hist.applied_at,
                "applied_by": hist.applied_by,
                "changes_count": count_changes(next_hist.config_content, hist.config_content),
            }
        )

    return {"histories": histories, "diffs": diffs}


def generate_diff_html(old_content: str, new_content: str) -> str:
    differ = difflib.HtmlDiff(wrapcolumn=80)
    diff_html = differ.make_table(
        old_content.splitlines(),
        new_content.splitlines(),
        "Old",
        "New",
        context=True,
        numlines=3,
    )
    return diff_html


def count_changes(old: str, new: str) -> int:
    matcher = difflib.SequenceMatcher(None, old, new)
    changes = sum(
        tag != "equal"
        for tag, _, _, _, _ in matcher.get_opcodes()
    )
    return changes


@router.get("/upgrade/batches", response_model=List[UpgradeBatchResponse])
async def list_upgrade_batches(
    status: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).order_by(UpgradeBatch.created_at.desc())
    if status:
        stmt = stmt.where(UpgradeBatch.status == status)
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    batches = result.scalars().all()

    responses = []
    for batch in batches:
        resp = UpgradeBatchResponse.model_validate(batch)
        if batch.target_firmware:
            resp.target_firmware_version = batch.target_firmware.version

        task_counts = await _get_batch_task_counts(batch.id, db)
        resp.total_gateways = task_counts["total"]
        resp.success_count = task_counts["success"]
        resp.failed_count = task_counts["failed"]
        resp.success_rate = (
            round(task_counts["success"] / max(task_counts["total"], 1) * 100, 2)
        )
        responses.append(resp)

    return responses


@router.get("/upgrade/batches/{batch_id}", response_model=UpgradeBatchResponse)
async def get_upgrade_batch(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).where(UpgradeBatch.id == batch_id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    resp = UpgradeBatchResponse.model_validate(batch)
    if batch.target_firmware:
        resp.target_firmware_version = batch.target_firmware.version

    task_counts = await _get_batch_task_counts(batch.id, db)
    resp.total_gateways = task_counts["total"]
    resp.success_count = task_counts["success"]
    resp.failed_count = task_counts["failed"]
    resp.success_rate = round(task_counts["success"] / max(task_counts["total"], 1) * 100, 2)

    return resp


@router.post("/upgrade/batches", response_model=UpgradeBatchResponse, status_code=201)
async def create_upgrade_batch(
    data: UpgradeBatchCreate,
    db: AsyncSession = Depends(get_db),
):
    stmt_fw = select(Firmware).where(Firmware.id == data.target_firmware_id)
    fw_result = await db.execute(stmt_fw)
    firmware = fw_result.scalar_one_or_none()
    if not firmware:
        raise HTTPException(status_code=404, detail="Firmware not found")

    gateway_stmt = select(Gateway)
    conditions = []
    if data.filter_model:
        conditions.append(Gateway.model == data.filter_model)
    if data.filter_location:
        conditions.append(Gateway.location.ilike(f"%{data.filter_location}%"))
    if data.filter_status:
        conditions.append(Gateway.status == data.filter_status)
    if conditions:
        gateway_stmt = gateway_stmt.where(and_(*conditions))

    gateway_stmt = gateway_stmt.where(Gateway.firmware_version != firmware.version)
    gw_result = await db.execute(gateway_stmt)
    matching_gateways = gw_result.scalars().all()

    if not matching_gateways:
        raise HTTPException(
            status_code=400,
            detail="No gateways match the filter criteria or already on target version",
        )

    batch = UpgradeBatch(
        id=str(uuid.uuid4()),
        name=data.name,
        description=data.description,
        target_firmware_id=data.target_firmware_id,
        filter_location=data.filter_location,
        filter_model=data.filter_model,
        filter_status=data.filter_status,
        batch_size=data.batch_size,
        success_threshold=data.success_threshold,
        created_by="admin",
    )
    db.add(batch)
    await db.flush()
    await db.refresh(batch)

    resp = UpgradeBatchResponse.model_validate(batch)
    resp.target_firmware_version = firmware.version
    resp.total_gateways = len(matching_gateways)

    return resp


@router.post("/upgrade/batches/{batch_id}/start")
async def start_upgrade_batch(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).where(UpgradeBatch.id == batch_id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    if batch.status not in (UpgradeBatchStatus.CREATED, UpgradeBatchStatus.PAUSED):
        raise HTTPException(status_code=400, detail="Batch cannot be started in current state")

    batch.status = UpgradeBatchStatus.RUNNING
    batch.started_at = datetime.now(timezone.utc)
    batch.current_batch = 1

    gateway_stmt = select(Gateway)
    conditions = []
    if batch.filter_model:
        conditions.append(Gateway.model == batch.filter_model)
    if batch.filter_location:
        conditions.append(Gateway.location.ilike(f"%{batch.filter_location}%"))
    if batch.filter_status:
        conditions.append(Gateway.status == batch.filter_status)
    if conditions:
        gateway_stmt = gateway_stmt.where(and_(*conditions))

    stmt_fw = select(Firmware).where(Firmware.id == batch.target_firmware_id)
    fw_result = await db.execute(stmt_fw)
    firmware = fw_result.scalar_one()

    gw_result = await db.execute(gateway_stmt)
    matching_gateways = gw_result.scalars().all()

    batch_end = min(batch.batch_size, len(matching_gateways))
    first_batch_gateways = matching_gateways[:batch_end]

    for gw in first_batch_gateways:
        task = UpgradeTask(
            id=str(uuid.uuid4()),
            gateway_id=gw.id,
            target_firmware_id=batch.target_firmware_id,
            status=UpgradeTaskStatus.PENDING,
        )
        db.add(task)

        await mqtt_manager.publish(
            f"gateway/{gw.id}/upgrade",
            str({
                "task_id": task.id,
                "target_version": firmware.version,
                "batch_id": batch_id,
            }),
        )

    await db.commit()

    return {"status": "started", "gateways_in_batch": len(first_batch_gateways)}


@router.post("/upgrade/batches/{batch_id}/pause")
async def pause_upgrade_batch(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).where(UpgradeBatch.id == batch_id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if batch.status != UpgradeBatchStatus.RUNNING:
        raise HTTPException(status_code=400, detail="Batch is not running")

    batch.status = UpgradeBatchStatus.PAUSED
    await db.commit()
    return {"status": "paused"}


@router.post("/upgrade/batches/{batch_id}/resume")
async def resume_upgrade_batch(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).where(UpgradeBatch.id == batch_id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if batch.status != UpgradeBatchStatus.PAUSED:
        raise HTTPException(status_code=400, detail="Batch is not paused")

    batch.status = UpgradeBatchStatus.RUNNING
    await db.commit()
    return {"status": "resumed"}


@router.post("/upgrade/batches/{batch_id}/cancel")
async def cancel_upgrade_batch(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeBatch).where(UpgradeBatch.id == batch_id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    batch.status = UpgradeBatchStatus.CANCELLED
    batch.completed_at = datetime.now(timezone.utc)
    await db.commit()
    return {"status": "cancelled"}


@router.get("/upgrade/batches/{batch_id}/tasks")
async def get_batch_tasks(
    batch_id: str,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UpgradeTask).where(
        UpgradeTask.id.startswith(f"{batch_id}_")
    )
    if status:
        stmt = stmt.where(UpgradeTask.status == status)
    stmt = stmt.order_by(UpgradeTask.created_at.desc())
    result = await db.execute(stmt)
    tasks = result.scalars().all()
    return {"tasks": tasks}


@router.get("/upgrade/batches/{batch_id}/failures")
async def get_batch_failures(
    batch_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(
            UpgradeTask.id,
            UpgradeTask.gateway_id,
            Gateway.name.label("gateway_name"),
            UpgradeTask.error_message,
            UpgradeTask.completed_at,
        )
        .join(Gateway, Gateway.id == UpgradeTask.gateway_id)
        .where(
            UpgradeTask.id.startswith(f"{batch_id}_"),
            UpgradeTask.status == UpgradeTaskStatus.FAILED,
        )
        .order_by(UpgradeTask.completed_at.desc())
    )
    result = await db.execute(stmt)
    failures = []
    for row in result.all():
        failures.append(
            {
                "task_id": row.id,
                "gateway_id": row.gateway_id,
                "gateway_name": row.gateway_name,
                "error_message": row.error_message,
                "failed_at": row.completed_at,
            }
        )
    return {"failures": failures, "count": len(failures)}


async def _get_batch_task_counts(batch_id: str, db: AsyncSession) -> dict:
    stmt = select(UpgradeTask).where(UpgradeTask.id.startswith(f"{batch_id}_"))
    result = await db.execute(stmt)
    tasks = result.scalars().all()

    total = len(tasks)
    success = sum(1 for t in tasks if t.status == UpgradeTaskStatus.SUCCESS)
    failed = sum(1 for t in tasks if t.status == UpgradeTaskStatus.FAILED)

    return {"total": total, "success": success, "failed": failed}


@router.get("/gateways/filters/options")
async def get_filter_options(db: AsyncSession = Depends(get_db)):
    models_stmt = select(Gateway.model).distinct()
    models_result = await db.execute(models_stmt)
    models = [r[0] for r in models_result.all()]

    locations_stmt = select(Gateway.location).distinct().where(Gateway.location.isnot(None))
    locations_result = await db.execute(locations_stmt)
    locations = [r[0] for r in locations_result.all()]

    return {
        "models": models,
        "locations": locations,
        "statuses": ["online", "offline", "maintenance"],
    }
