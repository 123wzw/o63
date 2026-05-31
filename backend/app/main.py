from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from app.config import settings
from app.database import init_db
from app.mqtt_client import mqtt_manager
from app.routers import gateways, config, firmware, upgrades, topology, websocket, sse, advanced, cache

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Gateway Platform...")
    await init_db()
    mqtt_manager.connect()
    yield
    logger.info("Shutting down Gateway Platform...")
    mqtt_manager.disconnect()


app = FastAPI(
    title="工业边缘网关管理平台",
    description="Industrial Edge Gateway Management Platform API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(gateways.router)
app.include_router(config.router)
app.include_router(firmware.router)
app.include_router(upgrades.router)
app.include_router(topology.router)
app.include_router(websocket.router)
app.include_router(sse.router)
app.include_router(advanced.router)
app.include_router(cache.router)


@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "service": "gateway-platform"}
