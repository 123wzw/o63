from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from datetime import datetime, timezone

from app.database import get_db
from app.models import Gateway, GatewayStatus, GatewayMetric
from app.schemas import TopologyNode, TopologyLink, TopologyResponse, GatewayMetricResponse

router = APIRouter(prefix="/api/topology", tags=["topology"])


@router.get("", response_model=TopologyResponse)
async def get_topology(db: AsyncSession = Depends(get_db)):
    stmt = select(Gateway)
    gateways = (await db.execute(stmt)).scalars().all()

    nodes = []
    links = []
    for gw in gateways:
        nodes.append(
            TopologyNode(
                id=gw.id,
                name=gw.name,
                model=gw.model,
                status=gw.status,
                ip_address=gw.ip_address,
                firmware_version=gw.firmware_version,
                location=gw.location,
            )
        )
        links.append(
            TopologyLink(
                source="platform",
                target=gw.id,
                link_type="mqtt",
            )
        )

    return TopologyResponse(nodes=nodes, links=links)


@router.get("/metrics/{gateway_id}", response_model=List[GatewayMetricResponse])
async def get_gateway_metrics(
    gateway_id: str,
    hours: int = Query(1, ge=1, le=168),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import text
    cutoff = datetime.now(timezone.utc).replace(
        hour=datetime.now(timezone.utc).hour - hours
    )
    stmt = (
        select(GatewayMetric)
        .where(GatewayMetric.gateway_id == gateway_id)
        .where(GatewayMetric.timestamp >= cutoff)
        .order_by(GatewayMetric.timestamp.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("/metrics/{gateway_id}")
async def ingest_metric(
    gateway_id: str,
    cpu_usage: Optional[float] = None,
    memory_usage: Optional[float] = None,
    disk_usage: Optional[float] = None,
    network_rx_bytes: Optional[float] = None,
    network_tx_bytes: Optional[float] = None,
    temperature: Optional[float] = None,
    db: AsyncSession = Depends(get_db),
):
    metric = GatewayMetric(
        gateway_id=gateway_id,
        cpu_usage=cpu_usage,
        memory_usage=memory_usage,
        disk_usage=disk_usage,
        network_rx_bytes=network_rx_bytes,
        network_tx_bytes=network_tx_bytes,
        temperature=temperature,
    )
    db.add(metric)
    await db.flush()
    return {"status": "ok"}
