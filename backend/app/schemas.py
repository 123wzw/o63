from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from app.models import GatewayStatus, UpgradeTaskStatus


class GatewayCreate(BaseModel):
    id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=128)
    model: str = Field(..., max_length=64)
    serial_number: str = Field(..., max_length=128)
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    firmware_version: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None


class GatewayUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    status: Optional[GatewayStatus] = None


class GatewayResponse(BaseModel):
    id: str
    name: str
    model: str
    serial_number: str
    ip_address: Optional[str]
    mac_address: Optional[str]
    firmware_version: Optional[str]
    status: GatewayStatus
    location: Optional[str]
    description: Optional[str]
    last_heartbeat: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConfigTemplateCreate(BaseModel):
    id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=128)
    description: Optional[str] = None
    template_content: str
    variables_schema: Optional[str] = None
    model_compatibility: Optional[str] = None


class ConfigTemplateResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    template_content: str
    variables_schema: Optional[str]
    model_compatibility: Optional[str]
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConfigApplyRequest(BaseModel):
    gateway_id: str
    template_id: str
    variables: dict = {}


class ConfigHistoryResponse(BaseModel):
    id: str
    gateway_id: str
    template_id: Optional[str]
    config_content: str
    variables_used: Optional[str]
    applied_by: Optional[str]
    applied_at: datetime
    rollback_content: Optional[str]

    class Config:
        from_attributes = True


class FirmwareUploadResponse(BaseModel):
    id: str
    version: str
    model: str
    file_size: int
    checksum_md5: str
    checksum_sha256: str
    created_at: datetime

    class Config:
        from_attributes = True


class DiffPatchRequest(BaseModel):
    source_firmware_id: str
    target_firmware_id: str


class DiffPatchResponse(BaseModel):
    id: str
    source_version: str
    target_version: str
    model: str
    patch_file_path: str
    patch_size: int
    checksum_md5: str
    created_at: datetime

    class Config:
        from_attributes = True


class UpgradeTaskCreate(BaseModel):
    gateway_id: str
    target_firmware_id: str
    use_diff: bool = True
    scheduled_at: Optional[datetime] = None


class UpgradeTaskResponse(BaseModel):
    id: str
    gateway_id: str
    target_firmware_id: str
    diff_patch_id: Optional[str]
    status: UpgradeTaskStatus
    progress: int
    error_message: Optional[str]
    scheduled_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class GatewayMetricResponse(BaseModel):
    gateway_id: str
    cpu_usage: Optional[float]
    memory_usage: Optional[float]
    disk_usage: Optional[float]
    network_rx_bytes: Optional[float]
    network_tx_bytes: Optional[float]
    temperature: Optional[float]
    timestamp: datetime

    class Config:
        from_attributes = True


class TopologyNode(BaseModel):
    id: str
    name: str
    model: str
    status: GatewayStatus
    ip_address: Optional[str]
    firmware_version: Optional[str]
    location: Optional[str]


class TopologyLink(BaseModel):
    source: str
    target: str
    link_type: str = "mqtt"


class TopologyResponse(BaseModel):
    nodes: List[TopologyNode]
    links: List[TopologyLink]


class UpgradeProgressEvent(BaseModel):
    task_id: str
    gateway_id: str
    status: UpgradeTaskStatus
    progress: int
    error_message: Optional[str] = None
    timestamp: datetime


class ConfigDiffResponse(BaseModel):
    history_id: str
    gateway_id: str
    old_content: str
    new_content: str
    diff_html: Optional[str] = None


class UpgradeBatchCreate(BaseModel):
    name: str
    description: Optional[str] = None
    target_firmware_id: str
    filter_location: Optional[str] = None
    filter_model: Optional[str] = None
    filter_status: Optional[str] = None
    batch_size: int = 10
    success_threshold: float = 95.0


class UpgradeBatchResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    target_firmware_id: str
    target_firmware_version: Optional[str] = None
    filter_location: Optional[str]
    filter_model: Optional[str]
    filter_status: Optional[str]
    batch_size: int
    success_threshold: float
    current_batch: int
    status: str
    created_by: Optional[str]
    total_gateways: Optional[int] = 0
    success_count: Optional[int] = 0
    failed_count: Optional[int] = 0
    success_rate: Optional[float] = 0
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class CacheDiagnosticResponse(BaseModel):
    id: str
    gateway_id: str
    cache_size: int
    cache_used: int
    hit_count: int
    miss_count: int
    eviction_count: int
    error_count: int
    hit_rate: float
    top_error_keys: Optional[dict] = None
    sampled_at: datetime

    class Config:
        from_attributes = True


class DiagnosticCommandResponse(BaseModel):
    success: bool
    command_id: str
    message: str
