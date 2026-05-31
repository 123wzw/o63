from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
import uuid
import hashlib
import os
import aiofiles
from datetime import datetime, timezone

from app.database import get_db
from app.models import Firmware, DiffPatch, Gateway
from app.schemas import FirmwareUploadResponse, DiffPatchRequest, DiffPatchResponse
from app.config import settings

router = APIRouter(prefix="/api/firmware", tags=["firmware"])


def _compute_checksums(data: bytes):
    md5 = hashlib.md5(data).hexdigest()
    sha256 = hashlib.sha256(data).hexdigest()
    return md5, sha256


@router.get("", response_model=List[FirmwareUploadResponse])
async def list_firmware(
    model: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Firmware).order_by(Firmware.created_at.desc())
    if model:
        stmt = stmt.where(Firmware.model == model)
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("/upload", response_model=FirmwareUploadResponse, status_code=201)
async def upload_firmware(
    version: str = ...,
    model: str = ...,
    description: Optional[str] = None,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    md5, sha256 = _compute_checksums(content)

    existing = await db.execute(
        select(Firmware).where(
            Firmware.version == version, Firmware.model == model
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Firmware version already exists")

    firmware_id = str(uuid.uuid4())
    storage_dir = os.path.join(settings.FIRMWARE_STORAGE_PATH, model)
    os.makedirs(storage_dir, exist_ok=True)
    file_path = os.path.join(storage_dir, f"{version}_{firmware_id}.bin")

    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)

    firmware = Firmware(
        id=firmware_id,
        version=version,
        model=model,
        file_path=file_path,
        file_size=len(content),
        checksum_md5=md5,
        checksum_sha256=sha256,
        description=description,
        is_latest=True,
    )

    prev_latest = await db.execute(
        select(Firmware).where(Firmware.model == model, Firmware.is_latest == True)
    )
    prev = prev_latest.scalar_one_or_none()
    if prev:
        prev.is_latest = False

    db.add(firmware)
    await db.flush()
    await db.refresh(firmware)
    return firmware


@router.get("/{firmware_id}", response_model=FirmwareUploadResponse)
async def get_firmware(firmware_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Firmware).where(Firmware.id == firmware_id)
    result = await db.execute(stmt)
    firmware = result.scalar_one_or_none()
    if not firmware:
        raise HTTPException(status_code=404, detail="Firmware not found")
    return firmware


@router.delete("/{firmware_id}", status_code=204)
async def delete_firmware(firmware_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Firmware).where(Firmware.id == firmware_id)
    result = await db.execute(stmt)
    firmware = result.scalar_one_or_none()
    if not firmware:
        raise HTTPException(status_code=404, detail="Firmware not found")
    if os.path.exists(firmware.file_path):
        os.remove(firmware.file_path)
    await db.delete(firmware)


@router.post("/diff", response_model=DiffPatchResponse, status_code=201)
async def generate_diff_patch(
    data: DiffPatchRequest, db: AsyncSession = Depends(get_db)
):
    source_stmt = select(Firmware).where(Firmware.id == data.source_firmware_id)
    source_result = await db.execute(source_stmt)
    source_fw = source_result.scalar_one_or_none()
    if not source_fw:
        raise HTTPException(status_code=404, detail="Source firmware not found")

    target_stmt = select(Firmware).where(Firmware.id == data.target_firmware_id)
    target_result = await db.execute(target_stmt)
    target_fw = target_result.scalar_one_or_none()
    if not target_fw:
        raise HTTPException(status_code=404, detail="Target firmware not found")

    if source_fw.model != target_fw.model:
        raise HTTPException(
            status_code=400, detail="Source and target firmware must be the same model"
        )

    existing_patch = await db.execute(
        select(DiffPatch).where(
            DiffPatch.source_version == source_fw.version,
            DiffPatch.target_version == target_fw.version,
            DiffPatch.model == source_fw.model,
        )
    )
    if existing_patch.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Diff patch already exists")

    import httpx
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{settings.DIFF_ENGINE_URL}/api/diff/generate",
                json={
                    "source_firmware_path": source_fw.file_path,
                    "target_firmware_path": target_fw.file_path,
                    "model": source_fw.model,
                    "source_version": source_fw.version,
                    "target_version": target_fw.version,
                },
                timeout=300.0,
            )
            resp.raise_for_status()
            diff_result = resp.json()
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=502, detail=f"Diff engine error: {e}"
            )

    patch = DiffPatch(
        id=str(uuid.uuid4()),
        source_version=source_fw.version,
        target_version=target_fw.version,
        model=source_fw.model,
        patch_file_path=diff_result["patch_file_path"],
        patch_size=diff_result["patch_size"],
        source_firmware_id=source_fw.id,
        target_firmware_id=target_fw.id,
        checksum_md5=diff_result["checksum_md5"],
    )
    db.add(patch)
    await db.flush()
    await db.refresh(patch)
    return patch


@router.get("/diff/patches", response_model=List[DiffPatchResponse])
async def list_diff_patches(
    model: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DiffPatch).order_by(DiffPatch.created_at.desc())
    if model:
        stmt = stmt.where(DiffPatch.model == model)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/stats/summary")
async def firmware_stats(db: AsyncSession = Depends(get_db)):
    fw_count = await db.execute(select(func.count(Firmware.id)))
    patch_count = await db.execute(select(func.count(DiffPatch.id)))
    models = await db.execute(
        select(Firmware.model, func.count(Firmware.id))
        .group_by(Firmware.model)
    )
    return {
        "total_firmwares": fw_count.scalar(),
        "total_patches": patch_count.scalar(),
        "models": [{"model": m, "count": c} for m, c in models.all()],
    }
