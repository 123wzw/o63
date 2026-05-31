from sqlalchemy import Column, String, Integer, DateTime, Boolean, Text, Float, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from app.database import Base


class GatewayStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"
    UPGRADING = "upgrading"


class UpgradeTaskStatus(str, enum.Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    INSTALLING = "installing"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class UpgradeBatchStatus(str, enum.Enum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Gateway(Base):
    __tablename__ = "gateways"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    model = Column(String(64), nullable=False)
    serial_number = Column(String(128), unique=True, nullable=False)
    ip_address = Column(String(45), nullable=True)
    mac_address = Column(String(17), nullable=True)
    firmware_version = Column(String(64), nullable=True)
    status = Column(SAEnum(GatewayStatus), default=GatewayStatus.OFFLINE)
    location = Column(String(256), nullable=True)
    description = Column(Text, nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    config_histories = relationship("ConfigHistory", back_populates="gateway", lazy="selectin")
    upgrade_tasks = relationship("UpgradeTask", back_populates="gateway", lazy="selectin")

    def __repr__(self):
        return f"<Gateway {self.name} ({self.id})>"


class ConfigTemplate(Base):
    __tablename__ = "config_templates"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    template_content = Column(Text, nullable=False)
    variables_schema = Column(Text, nullable=True)
    model_compatibility = Column(String(64), nullable=True)
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<ConfigTemplate {self.name} v{self.version}>"


class ConfigHistory(Base):
    __tablename__ = "config_histories"

    id = Column(String(64), primary_key=True)
    gateway_id = Column(String(64), ForeignKey("gateways.id"), nullable=False)
    template_id = Column(String(64), ForeignKey("config_templates.id"), nullable=True)
    config_content = Column(Text, nullable=False)
    variables_used = Column(Text, nullable=True)
    applied_by = Column(String(128), nullable=True)
    applied_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    rollback_content = Column(Text, nullable=True)

    gateway = relationship("Gateway", back_populates="config_histories")


class Firmware(Base):
    __tablename__ = "firmwares"

    id = Column(String(64), primary_key=True)
    version = Column(String(64), nullable=False)
    model = Column(String(64), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer, nullable=False)
    checksum_md5 = Column(String(32), nullable=False)
    checksum_sha256 = Column(String(64), nullable=False)
    description = Column(Text, nullable=True)
    is_latest = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Firmware {self.model} v{self.version}>"


class DiffPatch(Base):
    __tablename__ = "diff_patches"

    id = Column(String(64), primary_key=True)
    source_version = Column(String(64), nullable=False)
    target_version = Column(String(64), nullable=False)
    model = Column(String(64), nullable=False)
    patch_file_path = Column(String(512), nullable=False)
    patch_size = Column(Integer, nullable=False)
    source_firmware_id = Column(String(64), ForeignKey("firmwares.id"), nullable=False)
    target_firmware_id = Column(String(64), ForeignKey("firmwares.id"), nullable=False)
    checksum_md5 = Column(String(32), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class UpgradeTask(Base):
    __tablename__ = "upgrade_tasks"

    id = Column(String(64), primary_key=True)
    gateway_id = Column(String(64), ForeignKey("gateways.id"), nullable=False)
    target_firmware_id = Column(String(64), ForeignKey("firmwares.id"), nullable=False)
    diff_patch_id = Column(String(64), ForeignKey("diff_patches.id"), nullable=True)
    status = Column(SAEnum(UpgradeTaskStatus), default=UpgradeTaskStatus.PENDING)
    progress = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    scheduled_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    gateway = relationship("Gateway", back_populates="upgrade_tasks")


class UpgradeBatch(Base):
    __tablename__ = "upgrade_batches"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    target_firmware_id = Column(String(64), ForeignKey("firmwares.id"), nullable=False)
    filter_location = Column(String(256), nullable=True)
    filter_model = Column(String(64), nullable=True)
    filter_status = Column(String(32), nullable=True)
    batch_size = Column(Integer, nullable=False, default=10)
    success_threshold = Column(Float, default=95.0)
    current_batch = Column(Integer, default=0)
    status = Column(SAEnum(UpgradeBatchStatus), default=UpgradeBatchStatus.CREATED)
    created_by = Column(String(128), nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    target_firmware = relationship("Firmware")


class CacheDiagnostic(Base):
    __tablename__ = "cache_diagnostics"

    id = Column(String(64), primary_key=True)
    gateway_id = Column(String(64), ForeignKey("gateways.id"), nullable=False)
    cache_size = Column(Integer, nullable=False)
    cache_used = Column(Integer, nullable=False)
    hit_count = Column(Integer, default=0)
    miss_count = Column(Integer, default=0)
    eviction_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    hit_rate = Column(Float, default=0.0)
    top_error_keys = Column(Text, nullable=True)
    sampled_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    gateway = relationship("Gateway")


class GatewayMetric(Base):
    __tablename__ = "gateway_metrics"
    __table_args__ = (
        {"schema": "timeseries"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    gateway_id = Column(String(64), nullable=False, index=True)
    cpu_usage = Column(Float, nullable=True)
    memory_usage = Column(Float, nullable=True)
    disk_usage = Column(Float, nullable=True)
    network_rx_bytes = Column(Float, nullable=True)
    network_tx_bytes = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
