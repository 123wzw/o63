from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
import uuid
import json
from datetime import datetime, timezone
from jinja2 import Environment, BaseLoader, TemplateSyntaxError
from pydantic import BaseModel

from app.database import get_db
from app.models import ConfigTemplate, ConfigHistory, Gateway
from app.schemas import (
    ConfigTemplateCreate,
    ConfigTemplateResponse,
    ConfigApplyRequest,
    ConfigHistoryResponse,
)
from app.mqtt_client import mqtt_manager

router = APIRouter(prefix="/api/config", tags=["config"])

jinja_env = Environment(loader=BaseLoader())

CONFIG_APPLY_TIMEOUT_SECONDS = 30


class ConfigApplyResponse(BaseModel):
    history: ConfigHistoryResponse
    publish_status: dict


@router.get("/templates", response_model=List[ConfigTemplateResponse])
async def list_templates(db: AsyncSession = Depends(get_db)):
    stmt = select(ConfigTemplate).order_by(ConfigTemplate.updated_at.desc())
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/templates/{template_id}", response_model=ConfigTemplateResponse)
async def get_template(template_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(ConfigTemplate).where(ConfigTemplate.id == template_id)
    result = await db.execute(stmt)
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


@router.post("/templates", response_model=ConfigTemplateResponse, status_code=201)
async def create_template(
    data: ConfigTemplateCreate, db: AsyncSession = Depends(get_db)
):
    try:
        jinja_env.parse(data.template_content)
    except TemplateSyntaxError as e:
        raise HTTPException(status_code=400, detail=f"Invalid Jinja2 template: {e}")

    template = ConfigTemplate(
        id=data.id or str(uuid.uuid4()),
        name=data.name,
        description=data.description,
        template_content=data.template_content,
        variables_schema=data.variables_schema,
        model_compatibility=data.model_compatibility,
    )
    db.add(template)
    await db.flush()
    await db.refresh(template)
    return template


@router.put("/templates/{template_id}", response_model=ConfigTemplateResponse)
async def update_template(
    template_id: str, data: ConfigTemplateCreate, db: AsyncSession = Depends(get_db)
):
    stmt = select(ConfigTemplate).where(ConfigTemplate.id == template_id)
    result = await db.execute(stmt)
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    try:
        jinja_env.parse(data.template_content)
    except TemplateSyntaxError as e:
        raise HTTPException(status_code=400, detail=f"Invalid Jinja2 template: {e}")

    template.name = data.name
    template.description = data.description
    template.template_content = data.template_content
    template.variables_schema = data.variables_schema
    template.model_compatibility = data.model_compatibility
    template.version += 1
    template.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(template)
    return template


@router.delete("/templates/{template_id}", status_code=204)
async def delete_template(template_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(ConfigTemplate).where(ConfigTemplate.id == template_id)
    result = await db.execute(stmt)
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.delete(template)


@router.post("/apply", response_model=ConfigApplyResponse, status_code=201)
async def apply_config(data: ConfigApplyRequest, db: AsyncSession = Depends(get_db)):
    stmt_gw = select(Gateway).where(Gateway.id == data.gateway_id)
    gw_result = await db.execute(stmt_gw)
    gateway = gw_result.scalar_one_or_none()
    if not gateway:
        raise HTTPException(status_code=404, detail="Gateway not found")

    stmt_tmpl = select(ConfigTemplate).where(ConfigTemplate.id == data.template_id)
    tmpl_result = await db.execute(stmt_tmpl)
    template = tmpl_result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    if template.model_compatibility and template.model_compatibility != gateway.model:
        raise HTTPException(
            status_code=400,
            detail=f"Template incompatible: template requires {template.model_compatibility}, gateway is {gateway.model}",
        )

    try:
        jinja_template = jinja_env.from_string(template.template_content)
        rendered_config = jinja_template.render(**data.variables)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Template rendering failed: {e}")

    current_config_stmt = (
        select(ConfigHistory)
        .where(ConfigHistory.gateway_id == data.gateway_id)
        .order_by(ConfigHistory.applied_at.desc())
        .limit(1)
    )
    current_result = await db.execute(current_config_stmt)
    current_config = current_result.scalar_one_or_none()
    rollback_content = current_config.config_content if current_config else None

    history = ConfigHistory(
        id=str(uuid.uuid4()),
        gateway_id=data.gateway_id,
        template_id=template.id,
        config_content=rendered_config,
        variables_used=json.dumps(data.variables),
        applied_by="admin",
        rollback_content=rollback_content,
    )
    db.add(history)
    await db.flush()
    await db.refresh(history)

    mqtt_status = {
        "success": False,
        "queued": False,
        "reason": None,
        "mqtt_connected": mqtt_manager.is_connected(),
        "pending_queue_size": mqtt_manager.queue_size(),
    }

    try:
        publish_result = await mqtt_manager.publish_with_retry(
            f"gateway/{gateway.id}/config",
            rendered_config,
            max_retries=2,
            timeout_per_attempt=5,
        )
        mqtt_status.update(publish_result)

        if not publish_result["success"] and not publish_result["queued"]:
            raise HTTPException(
                status_code=503,
                detail={
                    "message": "Config saved but failed to publish to MQTT",
                    "mqtt_status": mqtt_status,
                },
            )

    except HTTPException:
        raise
    except Exception as e:
        mqtt_status["reason"] = str(e)
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Config saved but MQTT publish failed",
                "error": str(e),
                "mqtt_status": mqtt_status,
            },
        )

    return ConfigApplyResponse(
        history=history,
        publish_status=mqtt_status,
    )


@router.get(
    "/history/{gateway_id}", response_model=List[ConfigHistoryResponse]
)
async def get_config_history(
    gateway_id: str, limit: int = 20, db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(ConfigHistory)
        .where(ConfigHistory.gateway_id == gateway_id)
        .order_by(ConfigHistory.applied_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("/rollback/{history_id}", response_model=ConfigApplyResponse)
async def rollback_config(history_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(ConfigHistory).where(ConfigHistory.id == history_id)
    result = await db.execute(stmt)
    history = result.scalar_one_or_none()
    if not history:
        raise HTTPException(status_code=404, detail="Config history not found")
    if not history.rollback_content:
        raise HTTPException(status_code=400, detail="No rollback content available")

    new_history = ConfigHistory(
        id=str(uuid.uuid4()),
        gateway_id=history.gateway_id,
        config_content=history.rollback_content,
        applied_by="admin",
        rollback_content=history.config_content,
    )
    db.add(new_history)
    await db.flush()
    await db.refresh(new_history)

    mqtt_status = {
        "success": False,
        "queued": False,
        "reason": None,
        "mqtt_connected": mqtt_manager.is_connected(),
    }

    stmt_gw = select(Gateway).where(Gateway.id == history.gateway_id)
    gw_result = await db.execute(stmt_gw)
    gateway = gw_result.scalar_one_or_none()

    if gateway:
        try:
            publish_result = await mqtt_manager.publish_with_retry(
                f"gateway/{gateway.id}/config",
                history.rollback_content,
                max_retries=2,
                timeout_per_attempt=5,
            )
            mqtt_status.update(publish_result)
        except Exception as e:
            mqtt_status["reason"] = str(e)

    return ConfigApplyResponse(
        history=new_history,
        publish_status=mqtt_status,
    )


@router.get("/mqtt/status")
async def get_mqtt_status():
    return mqtt_manager.get_status()
