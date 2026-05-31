from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
import asyncio
import json
from datetime import datetime, timezone

from app.database import get_db, async_session
from app.models import UpgradeTask, UpgradeTaskStatus

router = APIRouter(prefix="/api/sse", tags=["sse"])


@router.get("/upgrades")
async def upgrade_sse():
    async def event_generator():
        while True:
            async with async_session() as db:
                stmt = select(UpgradeTask).order_by(UpgradeTask.created_at.desc()).limit(20)
                result = await db.execute(stmt)
                tasks = result.scalars().all()

                data = [
                    {
                        "id": t.id,
                        "gateway_id": t.gateway_id,
                        "status": t.status.value if isinstance(t.status, UpgradeTaskStatus) else t.status,
                        "progress": t.progress,
                        "error_message": t.error_message,
                        "timestamp": str(datetime.now(timezone.utc)),
                    }
                    for t in tasks
                ]
                yield f"data: {json.dumps(data)}\n\n"
            await asyncio.sleep(3)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/dashboard")
async def dashboard_sse():
    async def event_generator():
        while True:
            from app.routers.upgrades import upgrade_dashboard
            async with async_session() as db:
                total = await db.execute(select(UpgradeTask))
                stats = {
                    "timestamp": str(datetime.now(timezone.utc)),
                    "message": "dashboard_update",
                }
                yield f"data: {json.dumps(stats)}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
