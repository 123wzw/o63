from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func
from typing import List, Optional
import uuid
from datetime import datetime, timezone

from app.database import get_db
from app.models import Gateway, GatewayStatus
from app.schemas import GatewayCreate, GatewayUpdate, GatewayResponse

router = APIRouter(prefix="/api/gateways", tags=["gateways"])


@router.get("", response_model=List[GatewayResponse])
async def list_gateways(
    status: Optional[GatewayStatus] = None,
    model: Optional[str] = None,
    search: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Gateway)
    if status:
        stmt = stmt.where(Gateway.status == status)
    if model:
        stmt = stmt.where(Gateway.model == model)
    if search:
        stmt = stmt.where(
            (Gateway.name.ilike(f"%{search}%"))
            | (Gateway.serial_number.ilike(f"%{search}%"))
            | (Gateway.location.ilike(f"%{search}%"))
        )
    stmt = stmt.offset(offset).limit(limit).order_by(Gateway.created_at.desc())
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/count")
async def count_gateways(
    status: Optional[GatewayStatus] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(func.count(Gateway.id))
    if status:
        stmt = stmt.where(Gateway.status == status)
    result = await db.execute(stmt)
    return {"total": result.scalar()}


@router.get("/{gateway_id}", response_model=GatewayResponse)
async def get_gateway(gateway_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")
    return gateway


@router.post("", response_model=GatewayResponse, status_code=201)
async def create_gateway(data: GatewayCreate, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(
        select(Gateway).where(Gateway.serial_number == data.serial_number)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Serial number already exists")

    gateway = Gateway(
        id=data.id or str(uuid.uuid4()),
        name=data.name,
        model=data.model,
        serial_number=data.serial_number,
        ip_address=data.ip_address,
        mac_address=data.mac_address,
        firmware_version=data.firmware_version,
        status=GatewayStatus.OFFLINE,
        location=data.location,
        description=data.description,
    )
    db.add(gateway)
    await db.flush()
    await db.refresh(gateway)
    return gateway


@router.put("/{gateway_id}", response_model=GatewayResponse)
async def update_gateway(
    gateway_id: str, data: GatewayUpdate, db: AsyncSession = Depends(get_db)
):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(gateway, key, value)
    gateway.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(gateway)
    return gateway


@router.delete("/{gateway_id}", status_code=204)
async def delete_gateway(gateway_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")
    await db.delete(gateway)


@router.post("/{gateway_id}/heartbeat")
async def gateway_heartbeat(gateway_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    gateway.last_heartbeat = datetime.now(timezone.utc)
    gateway.status = GatewayStatus.ONLINE
    gateway.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return {"status": "ok"}
