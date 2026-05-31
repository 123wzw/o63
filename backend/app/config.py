from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://gateway:gateway_secret_2024@localhost:5432/gateway_platform"
    MQTT_BROKER_HOST: str = "localhost"
    MQTT_BROKER_PORT: int = 1883
    MQTT_USERNAME: str = ""
    MQTT_PASSWORD: str = ""
    DIFF_ENGINE_URL: str = "http://localhost:8001"
    CORS_ORIGINS: List[str] = ["http://localhost:5173"]
    FIRMWARE_STORAGE_PATH: str = "/data/firmware"
    TEMPLATE_PATH: str = "/app/templates"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
