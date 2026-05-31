import asyncio
import json
import logging
import time
from typing import Optional, Callable, Any
from collections import deque
import paho.mqtt.client as mqtt
from app.config import settings

logger = logging.getLogger(__name__)

MAX_PUBLISH_WAIT_SECONDS = 5
MAX_RETRY_ATTEMPTS = 3
MAX_QUEUE_SIZE = 1000


class MQTTNotConnectedError(Exception):
    pass


class MQTTPublishTimeoutError(Exception):
    pass


class MQTTManager:
    def __init__(self):
        self.client: Optional[mqtt.Client] = None
        self._connected = False
        self._connecting = False
        self._last_connect_attempt = 0
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        self._pending_messages: deque[tuple[str, str, int, int]] = deque()
        self._pending_callbacks: dict[int, asyncio.Future] = {}
        self._next_mid = 1
        self._subscriptions = set()

    def is_connected(self) -> bool:
        return self._connected and self.client is not None

    def queue_size(self) -> int:
        return len(self._pending_messages)

    def connect(self) -> bool:
        if self._connected or self._connecting:
            return self._connected

        now = time.time()
        if now - self._last_connect_attempt < self._reconnect_delay:
            return False

        self._connecting = True
        self._last_connect_attempt = now

        try:
            self.client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=f"gateway-platform-server-{int(time.time())}",
                clean_session=True,
            )

            if settings.MQTT_USERNAME:
                self.client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

            self.client.on_connect = self._on_connect
            self.client.on_publish = self._on_publish
            self.client.on_message = self._on_message
            self.client.on_disconnect = self._on_disconnect

            self.client.connect(
                settings.MQTT_BROKER_HOST,
                settings.MQTT_BROKER_PORT,
                keepalive=30,
            )
            self.client.loop_start()

            logger.info(
                f"MQTT connecting to {settings.MQTT_BROKER_HOST}:{settings.MQTT_BROKER_PORT}"
            )
            return True

        except Exception as e:
            logger.error(f"MQTT connection failed: {e}")
            self._connecting = False
            self._schedule_reconnect()
            return False

    def _schedule_reconnect(self):
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
        self._connecting = False

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            self._connected = True
            self._connecting = False
            self._reconnect_delay = 1
            logger.info("MQTT connected successfully")

            topics = [
                "gateway/+/status",
                "gateway/+/heartbeat",
                "gateway/+/upgrade/progress",
                "gateway/+/metrics",
                "gateway/+/config/response",
                "gateway/+/command/response",
            ]
            for topic in topics:
                client.subscribe(topic, qos=1)
                self._subscriptions.add(topic)

            self._process_pending_queue()
        else:
            logger.error(f"MQTT connection failed with code: {rc}")
            self._connected = False
            self._connecting = False
            self._schedule_reconnect()

    def _on_publish(self, client, userdata, mid, reason_code, properties):
        if mid in self._pending_callbacks:
            future = self._pending_callbacks.pop(mid)
            if not future.done():
                if reason_code == 0:
                    future.set_result(True)
                else:
                    future.set_exception(Exception(f"Publish failed with reason: {reason_code}"))

    def _on_message(self, client, userdata, msg):
        try:
            topic = msg.topic
            payload = msg.payload.decode("utf-8")
            parts = topic.split("/")
            if len(parts) >= 3:
                gateway_id = parts[1]
                msg_type = parts[2]

                if msg_type == "heartbeat":
                    asyncio.create_task(self._handle_heartbeat(gateway_id))
                elif msg_type == "status":
                    asyncio.create_task(self._handle_status(gateway_id, payload))
                elif msg_type == "upgrade" and len(parts) >= 4 and parts[3] == "progress":
                    asyncio.create_task(self._handle_upgrade_progress(gateway_id, payload))
                elif msg_type == "metrics":
                    asyncio.create_task(self._handle_metrics(gateway_id, payload))
        except Exception as e:
            logger.error(f"MQTT message handling error: {e}")

    def _on_disconnect(self, client, userdata, flags, rc, properties=None):
        was_connected = self._connected
        self._connected = False
        self._connecting = False

        for future in self._pending_callbacks.values():
            if not future.done():
                future.set_exception(MQTTNotConnectedError("MQTT disconnected"))
        self._pending_callbacks.clear()

        if was_connected:
            logger.warning(f"MQTT disconnected: rc={rc}")

        if rc != 0:
            self._schedule_reconnect()

    def _process_pending_queue(self):
        while self._pending_messages and self._connected:
            topic, message, qos, retry = self._pending_messages.popleft()
            try:
                self._publish_sync(topic, message, qos, retry)
            except Exception as e:
                logger.warning(f"Failed to publish queued message: {e}")

    def _publish_sync(self, topic: str, message: str, qos: int = 1, retry_count: int = 0) -> int:
        if not self.client:
            raise MQTTNotConnectedError("MQTT client not initialized")

        msg_info = self.client.publish(topic, message, qos=qos)
        return msg_info.mid

    async def publish(
        self,
        topic: str,
        message: str,
        qos: int = 1,
        timeout: int = MAX_PUBLISH_WAIT_SECONDS,
        queue_on_failure: bool = True,
    ) -> dict[str, Any]:
        if not self.is_connected():
            if not self._connecting:
                self.connect()

            if queue_on_failure:
                if len(self._pending_messages) < MAX_QUEUE_SIZE:
                    self._pending_messages.append((topic, message, qos, 0))
                    logger.warning(
                        f"MQTT not connected, queued message (queue: {len(self._pending_messages)})"
                    )
                else:
                    logger.error("MQTT queue full, dropping message")
                return {
                    "success": False,
                    "queued": len(self._pending_messages) < MAX_QUEUE_SIZE,
                    "reason": "mqtt_not_connected",
                }
            raise MQTTNotConnectedError("MQTT broker is not connected")

        loop = asyncio.get_event_loop()
        future = loop.create_future()

        mid = self._next_mid
        self._next_mid += 1
        self._pending_callbacks[mid] = future

        try:
            self._publish_sync(topic, message, qos)
        except Exception as e:
            self._pending_callbacks.pop(mid, None)
            raise

        try:
            await asyncio.wait_for(future, timeout=timeout)
            return {
                "success": True,
                "queued": False,
                "reason": None,
            }
        except asyncio.TimeoutError:
            self._pending_callbacks.pop(mid, None)
            raise MQTTPublishTimeoutError(f"Publish timed out after {timeout}s")
        except Exception:
            self._pending_callbacks.pop(mid, None)
            raise

    async def publish_with_retry(
        self,
        topic: str,
        message: str,
        qos: int = 1,
        max_retries: int = MAX_RETRY_ATTEMPTS,
        timeout_per_attempt: int = MAX_PUBLISH_WAIT_SECONDS,
    ) -> dict[str, Any]:
        last_error = None

        for attempt in range(max_retries + 1):
            try:
                result = await self.publish(
                    topic,
                    message,
                    qos=qos,
                    timeout=timeout_per_attempt,
                    queue_on_failure=(attempt == max_retries),
                )
                if result["success"] or result["queued"]:
                    return result
            except (MQTTNotConnectedError, MQTTPublishTimeoutError) as e:
                last_error = str(e)
                if attempt < max_retries:
                    await asyncio.sleep(1 * (attempt + 1))
                    if not self.is_connected():
                        self.connect()
            except Exception as e:
                last_error = str(e)
                break

        return {
            "success": False,
            "queued": False,
            "reason": last_error or "max_retries_exceeded",
        }

    async def _handle_heartbeat(self, gateway_id: str):
        from app.database import async_session
        from app.models import Gateway, GatewayStatus
        from datetime import datetime, timezone
        from sqlalchemy import select

        async with async_session() as db:
            result = await db.execute(select(Gateway).where(Gateway.id == gateway_id))
            gw = result.scalar_one_or_none()
            if gw:
                gw.last_heartbeat = datetime.now(timezone.utc)
                gw.status = GatewayStatus.ONLINE
                await db.commit()

    async def _handle_status(self, gateway_id: str, payload: str):
        logger.info(f"Gateway {gateway_id} status: {payload}")

    async def _handle_upgrade_progress(self, gateway_id: str, payload: str):
        from app.database import async_session
        from app.models import UpgradeTask, UpgradeTaskStatus, Gateway, GatewayStatus
        from app.routers.websocket import ws_manager
        from datetime import datetime, timezone
        from sqlalchemy import select

        try:
            data = json.loads(payload)
            task_id = data.get("task_id")
            progress = data.get("progress", 0)
            status_str = data.get("status", "pending")

            async with async_session() as db:
                result = await db.execute(select(UpgradeTask).where(UpgradeTask.id == task_id))
                task = result.scalar_one_or_none()
                if task:
                    task.progress = progress
                    if status_str == "downloading":
                        task.status = UpgradeTaskStatus.DOWNLOADING
                        task.started_at = datetime.now(timezone.utc)
                    elif status_str == "installing":
                        task.status = UpgradeTaskStatus.INSTALLING
                    elif status_str == "success":
                        task.status = UpgradeTaskStatus.SUCCESS
                        task.progress = 100
                        task.completed_at = datetime.now(timezone.utc)
                        gw_result = await db.execute(
                            select(Gateway).where(Gateway.id == task.gateway_id)
                        )
                        gw = gw_result.scalar_one_or_none()
                        if gw:
                            gw.status = GatewayStatus.ONLINE
                    elif status_str == "failed":
                        task.status = UpgradeTaskStatus.FAILED
                        task.error_message = data.get("error", "Unknown error")
                        task.completed_at = datetime.now(timezone.utc)
                    await db.commit()

            await ws_manager.broadcast(
                {
                    "type": "upgrade_progress",
                    "task_id": task_id,
                    "gateway_id": gateway_id,
                    "progress": progress,
                    "status": status_str,
                    "timestamp": str(datetime.now(timezone.utc)),
                }
            )
        except Exception as e:
            logger.error(f"Upgrade progress handling error: {e}")

    async def _handle_metrics(self, gateway_id: str, payload: str):
        from app.database import async_session
        from app.models import GatewayMetric

        try:
            data = json.loads(payload)
            async with async_session() as db:
                metric = GatewayMetric(
                    gateway_id=gateway_id,
                    cpu_usage=data.get("cpu_usage"),
                    memory_usage=data.get("memory_usage"),
                    disk_usage=data.get("disk_usage"),
                    network_rx_bytes=data.get("network_rx_bytes"),
                    network_tx_bytes=data.get("network_tx_bytes"),
                    temperature=data.get("temperature"),
                )
                db.add(metric)
                await db.commit()
        except Exception as e:
            logger.error(f"Metrics ingestion error: {e}")

    def get_status(self) -> dict[str, Any]:
        return {
            "connected": self._connected,
            "connecting": self._connecting,
            "pending_queue_size": len(self._pending_messages),
            "pending_callbacks": len(self._pending_callbacks),
            "broker_host": settings.MQTT_BROKER_HOST,
            "broker_port": settings.MQTT_BROKER_PORT,
        }

    def disconnect(self):
        for future in self._pending_callbacks.values():
            if not future.done():
                future.cancel()
        self._pending_callbacks.clear()
        self._pending_messages.clear()

        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            self.client = None
            self._connected = False
            logger.info("MQTT disconnected")


mqtt_manager = MQTTManager()
