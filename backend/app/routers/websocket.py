from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
import asyncio
import json
from datetime import datetime, timezone

from app.database import get_db
from app.models import UpgradeTask, UpgradeTaskStatus
from app.schemas import UpgradeTaskResponse

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        data = json.dumps(message, default=str)
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(data)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conn)

    async def send_to_user(self, websocket: WebSocket, message: dict):
        try:
            await websocket.send_text(json.dumps(message, default=str))
        except Exception:
            self.disconnect(websocket)


ws_manager = ConnectionManager()


@router.websocket("/ws/upgrades")
async def upgrade_websocket(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


@router.websocket("/ws/metrics/{gateway_id}")
async def metrics_websocket(websocket: WebSocket, gateway_id: str):
    await websocket.accept()
    try:
        while True:
            await asyncio.sleep(2)
            async with async_session() as db:
                stmt = (
                    select(GatewayMetric)
                    .where(GatewayMetric.gateway_id == gateway_id)
                    .order_by(GatewayMetric.timestamp.desc())
                    .limit(1)
                )
                result = await db.execute(stmt)
                metric = result.scalar_one_or_none()
                if metric:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "gateway_id": metric.gateway_id,
                                "cpu_usage": metric.cpu_usage,
                                "memory_usage": metric.memory_usage,
                                "disk_usage": metric.disk_usage,
                                "temperature": metric.temperature,
                                "timestamp": str(metric.timestamp),
                            },
                            default=str,
                        )
                    )
    except WebSocketDisconnect:
        pass


from app.database import async_session
from app.models import GatewayMetric
