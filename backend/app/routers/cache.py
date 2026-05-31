from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
import uuid
import json
from datetime import datetime, timezone

from app.database import get_db
from app.models import Gateway, CacheDiagnostic
from app.schemas import CacheDiagnosticResponse, DiagnosticCommandResponse
from app.mqtt_client import mqtt_manager

router = APIRouter(prefix="/api/cache", tags=["cache"])


@router.get("/diagnostics/{gateway_id}", response_model=List[CacheDiagnosticResponse])
async def get_cache_diagnostics(
    gateway_id: str,
    limit: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    stmt = (
        select(CacheDiagnostic)
        .where(CacheDiagnostic.gateway_id == gateway_id)
        .order_by(CacheDiagnostic.sampled_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    diagnostics = result.scalars().all()

    responses = []
    for d in diagnostics:
        resp = CacheDiagnosticResponse.model_validate(d)
        if d.top_error_keys:
            try:
                resp.top_error_keys = json.loads(d.top_error_keys)
            except json.JSONDecodeError:
                resp.top_error_keys = None
        responses.append(resp)

    return responses


@router.get("/diagnostics/summary/{gateway_id}")
async def get_cache_summary(
    gateway_id: str,
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    since = datetime.now(timezone.utc).timestamp() - hours * 3600
    stmt = (
        select(CacheDiagnostic)
        .where(
            CacheDiagnostic.gateway_id == gateway_id,
            func.extract("epoch", CacheDiagnostic.sampled_at) >= since,
        )
        .order_by(CacheDiagnostic.sampled_at.asc())
    )
    result = await db.execute(stmt)
    diagnostics = list(result.scalars().all())

    if not diagnostics:
        return {
            "gateway_id": gateway_id,
            "gateway_name": gateway.name,
            "period_hours": hours,
            "samples_count": 0,
            "avg_hit_rate": 0,
            "min_hit_rate": 0,
            "max_hit_rate": 0,
            "total_hits": 0,
            "total_misses": 0,
            "total_errors": 0,
            "trend": "stable",
            "hit_rate_history": [],
            "latest": None,
        }

    hit_rates = [d.hit_rate for d in diagnostics]
    total_hits = sum(d.hit_count for d in diagnostics)
    total_misses = sum(d.miss_count for d in diagnostics)
    total_errors = sum(d.error_count for d in diagnostics)

    trend = "stable"
    if len(hit_rates) >= 5:
        recent_avg = sum(hit_rates[-5:]) / 5
        earlier_avg = sum(hit_rates[:5]) / 5
        if recent_avg - earlier_avg > 5:
            trend = "improving"
        elif earlier_avg - recent_avg > 5:
            trend = "declining"

    latest = diagnostics[-1]
    latest_dict = None
    if latest:
        latest_dict = CacheDiagnosticResponse.model_validate(latest).model_dump()
        if latest.top_error_keys:
            try:
                latest_dict["top_error_keys"] = json.loads(latest.top_error_keys)
            except json.JSONDecodeError:
                latest_dict["top_error_keys"] = None

    return {
        "gateway_id": gateway_id,
        "gateway_name": gateway.name,
        "period_hours": hours,
        "samples_count": len(diagnostics),
        "avg_hit_rate": round(sum(hit_rates) / len(hit_rates), 2),
        "min_hit_rate": round(min(hit_rates), 2),
        "max_hit_rate": round(max(hit_rates), 2),
        "total_hits": total_hits,
        "total_misses": total_misses,
        "total_errors": total_errors,
        "trend": trend,
        "hit_rate_history": [
            {"time": d.sampled_at.isoformat(), "hit_rate": d.hit_rate}
            for d in diagnostics
        ],
        "latest": latest_dict,
    }


@router.post("/diagnostics/collect/{gateway_id}", response_model=DiagnosticCommandResponse)
async def collect_cache_diagnostics(
    gateway_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Gateway).where(Gateway.id == gateway_id)
    result = await db.execute(stmt)
    gateway = result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    if not mqtt_manager.is_connected():
        raise HTTPException(
            status_code=503,
            detail="MQTT broker not connected, cannot send diagnostic command",
        )

    command_id = str(uuid.uuid4())
    command = {
        "command_id": command_id,
        "command": "collect_cache_stats",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    await mqtt_manager.publish(
        f"gateway/{gateway_id}/command/cache",
        json.dumps(command),
    )

    background_tasks.add_task(_wait_for_diagnostic_response, command_id, gateway_id, db)

    return DiagnosticCommandResponse(
        success=True,
        command_id=command_id,
        message=f"Diagnostic command sent to gateway {gateway_id}",
    )


@router.post("/diagnostics/collect-all", response_model=DiagnosticCommandResponse)
async def collect_all_cache_diagnostics(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Gateway).where(Gateway.status == "online")
    result = await db.execute(stmt)
    gateways = result.scalars().all()

    if not gateways:
        raise HTTPException(status_code=400, detail="No online gateways found")

    if not mqtt_manager.is_connected():
        raise HTTPException(
            status_code=503,
            detail="MQTT broker not connected",
        )

    for gw in gateways:
        command_id = str(uuid.uuid4())
        command = {
            "command_id": command_id,
            "command": "collect_cache_stats",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await mqtt_manager.publish(
            f"gateway/{gw.id}/command/cache",
            json.dumps(command),
        )

    return DiagnosticCommandResponse(
        success=True,
        command_id=str(uuid.uuid4()),
        message=f"Diagnostic commands sent to {len(gateways)} online gateways",
    )


async def _wait_for_diagnostic_response(
    command_id: str,
    gateway_id: str,
    db: AsyncSession,
):
    pass


@router.post("/diagnostics/report")
async def receive_cache_report(
    data: dict,
    db: AsyncSession = Depends(get_db),
):
    gateway_id = data.get("gateway_id")
    if not gateway_id:
        raise HTTPException(status_code=400, detail="gateway_id required")

    diagnostic = CacheDiagnostic(
        id=str(uuid.uuid4()),
        gateway_id=gateway_id,
        cache_size=data.get("cache_size", 0),
        cache_used=data.get("cache_used", 0),
        hit_count=data.get("hit_count", 0),
        miss_count=data.get("miss_count", 0),
        eviction_count=data.get("eviction_count", 0),
        error_count=data.get("error_count", 0),
        hit_rate=data.get("hit_rate", 0.0),
        top_error_keys=json.dumps(data.get("top_error_keys", []))
        if data.get("top_error_keys")
        else None,
        sampled_at=datetime.now(timezone.utc),
    )
    db.add(diagnostic)
    await db.commit()

    return {"status": "received", "diagnostic_id": diagnostic.id}


@router.get("/overview")
async def get_cache_overview(
    db: AsyncSession = Depends(get_db),
):
    latest_subquery = (
        select(
            CacheDiagnostic.gateway_id,
            func.max(CacheDiagnostic.sampled_at).label("latest_time"),
        )
        .group_by(CacheDiagnostic.gateway_id)
        .subquery()
    )

    stmt = (
        select(
            CacheDiagnostic,
            Gateway.name.label("gateway_name"),
            Gateway.status,
        )
        .join(
            latest_subquery,
            (CacheDiagnostic.gateway_id == latest_subquery.c.gateway_id)
            & (CacheDiagnostic.sampled_at == latest_subquery.c.latest_time),
        )
        .join(Gateway, Gateway.id == CacheDiagnostic.gateway_id)
    )
    result = await db.execute(stmt)
    rows = result.all()

    gateways = []
    total_hits = 0
    total_misses = 0
    avg_hit_rate_sum = 0

    for row in rows:
        diag = row.CacheDiagnostic
        total_hits += diag.hit_count
        total_misses += diag.miss_count
        avg_hit_rate_sum += diag.hit_rate

        gateways.append(
            {
                "gateway_id": diag.gateway_id,
                "gateway_name": row.gateway_name,
                "gateway_status": row.status,
                "hit_rate": diag.hit_rate,
                "cache_size": diag.cache_size,
                "cache_used": diag.cache_used,
                "error_count": diag.error_count,
                "sampled_at": diag.sampled_at,
                "status": "healthy"
                if diag.hit_rate >= 80
                else "warning"
                if diag.hit_rate >= 50
                else "critical",
            }
        )

    gateways_sorted = sorted(gateways, key=lambda g: g["hit_rate"])
    critical_count = sum(1 for g in gateways if g["status"] == "critical")
    warning_count = sum(1 for g in gateways if g["status"] == "warning")

    return {
        "total_gateways": len(gateways),
        "healthy_gateways": len(gateways) - critical_count - warning_count,
        "warning_gateways": warning_count,
        "critical_gateways": critical_count,
        "avg_hit_rate": round(avg_hit_rate_sum / max(len(gateways), 1), 2),
        "total_hits": total_hits,
        "total_misses": total_misses,
        "overall_hit_rate": round(
            total_hits / max(total_hits + total_misses, 1) * 100, 2
        ),
        "gateways": gateways_sorted,
    }
