"""
MQTT 协议规范 - 工业边缘网关通信
====================================

主题(Topic)结构:
  gateway/{gateway_id}/heartbeat         - 网关心跳上报
  gateway/{gateway_id}/status            - 网关状态变更通知
  gateway/{gateway_id}/config            - 配置下发 (平台 -> 网关)
  gateway/{gateway_id}/config/response   - 配置应用响应 (网关 -> 平台)
  gateway/{gateway_id}/upgrade           - 升级指令下发 (平台 -> 网关)
  gateway/{gateway_id}/upgrade/progress  - 升级进度上报 (网关 -> 平台)
  gateway/{gateway_id}/upgrade/cancel    - 升级取消指令
  gateway/{gateway_id}/metrics           - 时序监控数据上报 (网关 -> 平台)
  gateway/{gateway_id}/command           - 通用指令下发
  gateway/{gateway_id}/command/response  - 指令响应

心跳消息格式:
  Topic: gateway/{gateway_id}/heartbeat
  Payload: {"gateway_id": "xxx", "timestamp": 1234567890, "uptime": 86400}

状态消息格式:
  Topic: gateway/{gateway_id}/status
  Payload: {"gateway_id": "xxx", "status": "online|offline|maintenance", "firmware_version": "v1.0.0"}

配置下发格式:
  Topic: gateway/{gateway_id}/config
  Payload: <rendered config content string>

配置响应格式:
  Topic: gateway/{gateway_id}/config/response
  Payload: {"success": true, "message": "Config applied", "timestamp": 1234567890}

升级指令格式:
  Topic: gateway/{gateway_id}/upgrade
  Payload: {
    "task_id": "xxx",
    "target_version": "v2.0.0",
    "firmware_url": "/api/firmware/{id}/download",
    "checksum_sha256": "xxx",
    "use_diff": true,
    "patch_url": "/api/firmware/diff/{id}/download",
    "patch_checksum": "xxx"
  }

升级进度格式:
  Topic: gateway/{gateway_id}/upgrade/progress
  Payload: {
    "task_id": "xxx",
    "status": "downloading|installing|success|failed",
    "progress": 50,
    "error": null
  }

监控数据格式:
  Topic: gateway/{gateway_id}/metrics
  Payload: {
    "cpu_usage": 45.2,
    "memory_usage": 68.5,
    "disk_usage": 32.1,
    "network_rx_bytes": 1024000,
    "network_tx_bytes": 512000,
    "temperature": 42.5
  }

QoS 等级:
  - 心跳/监控数据: QoS 0 (最多一次)
  - 状态/进度: QoS 1 (至少一次)
  - 配置/升级指令: QoS 1 (至少一次)

保留消息:
  - gateway/{gateway_id}/status 使用 retain flag
"""

GATEWAY_HEARTBEAT_TOPIC = "gateway/{gateway_id}/heartbeat"
GATEWAY_STATUS_TOPIC = "gateway/{gateway_id}/status"
GATEWAY_CONFIG_TOPIC = "gateway/{gateway_id}/config"
GATEWAY_CONFIG_RESPONSE_TOPIC = "gateway/{gateway_id}/config/response"
GATEWAY_UPGRADE_TOPIC = "gateway/{gateway_id}/upgrade"
GATEWAY_UPGRADE_PROGRESS_TOPIC = "gateway/{gateway_id}/upgrade/progress"
GATEWAY_UPGRADE_CANCEL_TOPIC = "gateway/{gateway_id}/upgrade/cancel"
GATEWAY_METRICS_TOPIC = "gateway/{gateway_id}/metrics"
GATEWAY_COMMAND_TOPIC = "gateway/{gateway_id}/command"
GATEWAY_COMMAND_RESPONSE_TOPIC = "gateway/{gateway_id}/command/response"

PLATFORM_SUBSCRIBE_TOPICS = [
    "gateway/+/heartbeat",
    "gateway/+/status",
    "gateway/+/upgrade/progress",
    "gateway/+/metrics",
    "gateway/+/config/response",
    "gateway/+/command/response",
]
