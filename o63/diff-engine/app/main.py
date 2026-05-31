import bsdiff4
import hashlib
import os
import uuid
import logging
import asyncio
import resource
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from functools import wraps

from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import aiofiles

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="固件差分包生成服务",
    description="Firmware Diff Patch Generation Engine (bsdiff) with memory protection",
    version="2.0.0",
)

STORAGE_PATH = os.environ.get("STORAGE_PATH", "/data/firmware")

MAX_FILE_SIZE_MB = int(os.environ.get("MAX_DIFF_FILE_SIZE_MB", "64"))
MAX_TOTAL_MEMORY_MB = MAX_FILE_SIZE_MB * 5
MAX_EXECUTION_SECONDS = int(os.environ.get("MAX_DIFF_SECONDS", "300"))
MAX_CONCURRENT_TASKS = int(os.environ.get("MAX_DIFF_CONCURRENT", "2"))

_processing_semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)
_thread_pool = ThreadPoolExecutor(max_workers=MAX_CONCURRENT_TASKS)

class MemoryLimitExceeded(Exception):
    pass

class DiffGenerateRequest(BaseModel):
    source_firmware_path: str
    target_firmware_path: str
    model: str
    source_version: str
    target_version: str

class DiffGenerateResponse(BaseModel):
    patch_id: str
    patch_file_path: str
    patch_size: int
    source_size: int
    target_size: int
    compression_ratio: float
    checksum_md5: str
    warning: Optional[str] = None

class PatchApplyRequest(BaseModel):
    source_firmware_path: str
    patch_file_path: str
    expected_checksum_sha256: Optional[str] = None

class PatchApplyResponse(BaseModel):
    success: bool
    output_path: str
    output_size: int
    checksum_verified: bool

class DiffStatusResponse(BaseModel):
    task_id: str
    status: str
    progress: int
    message: Optional[str] = None
    result: Optional[DiffGenerateResponse] = None

def _check_memory_limit():
    try:
        import psutil = __import__('psutil')
        mem = psutil.virtual_memory()
        available_mb = mem.available / (1024 * 1024)
        if available_mb < MAX_TOTAL_MEMORY_MB + 128:
            raise MemoryLimitExceeded(
                f"Insufficient memory: {available_mb:.0f} MB available, "
                f"need at least {MAX_TOTAL_MEMORY_MB + 128} MB"
            )
        return available_mb
    except ImportError:
        return None

def _check_file_sizes(source_path: str, target_path: str) -> tuple[int, int]:
    source_size = os.path.getsize(source_path)
    target_size = os.path.getsize(target_path)
    max_size_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
    if source_size > max_size_bytes or target_size > max_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"File too large. Max supported size for diff is {MAX_FILE_SIZE_MB}MB. "
                f"Source: {source_size/(1024*1024):.1f}MB, Target: {target_size/(1024*1024):.1f}MB"
            ),
        )
    return source_size, target_size

def _md5_file_chunked(file_path: str, chunk_size: int = 8192 * 1024) -> str:
    md5 = hashlib.md5()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(chunk_size), b''):
            md5.update(chunk)
    return md5.hexdigest()

def _sha256_file_chunked(file_path: str, chunk_size: int = 8192 * 1024) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(chunk_size), b''):
            sha256.update(chunk)
    return sha256.hexdigest()

def _run_bsdiff_sync(source_path: str, target_path: str) -> bytes:
    with open(source_path, 'rb') as f:
        source_data = f.read()
    with open(target_path, 'rb') as f:
        target_data = f.read()
    return bsdiff4.diff(source_data, target_data)

def _run_bspatch_sync(source_data: bytes, patch_data: bytes) -> bytes:
    return bsdiff4.patch(source_data, patch_data)

@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "service": "diff-engine",
        "max_file_size_mb": MAX_FILE_SIZE_MB,
        "max_concurrent": MAX_CONCURRENT_TASKS,
    }

@app.post("/api/diff/generate", response_model=DiffGenerateResponse)
async def generate_diff_patch(req: DiffGenerateRequest):
    if not os.path.exists(req.source_firmware_path):
        raise HTTPException(status_code=404, detail="Source firmware file not found")
    if not os.path.exists(req.target_firmware_path):
        raise HTTPException(status_code=404, detail="Target firmware file not found")

    try:
        source_size, target_size = _check_file_sizes(req.source_firmware_path, req.target_firmware_path)
    except HTTPException:
        raise

    warning = None
    try:
        available_mem = _check_memory_limit()
    except MemoryLimitExceeded as e:
        warning = f"Memory warning: {str(e)}"
        logger.warning(warning)

    if (source_size + target_size) > 32 * 1024 * 1024 and available_mem and available_mem < (source_size + target_size) * 6 / (1024 / 1024):
        logger.warning(
            f"Generating diff may require significant memory. "
            f"Files: {source_size/(1024*1024):.1f}MB + {target_size/(1024*1024):.1f}MB"
        )

    logger.info(
        f"Generating diff patch: {req.source_version} -> {req.target_version} "
        f"({source_size} -> {target_size} bytes)"
    )

    try:
        async with _processing_semaphore:
            loop = asyncio.get_event_loop()
            try:
                patch_data = await asyncio.wait_for(
                    loop.run_in_executor(_thread_pool, _run_bsdiff_sync, req.source_firmware_path, req.target_firmware_path),
                    timeout=MAX_EXECUTION_SECONDS,
                )
            except FutureTimeoutError:
                raise HTTPException(
                    status_code=504,
                    detail=f"Diff generation timed out after {MAX_EXECUTION_SECONDS}s"
                )
    except HTTPException:
        raise
    except Exception as e:
        if isinstance(e, MemoryError):
            raise HTTPException(
                status_code=507,
                detail="Out of memory while generating diff. "
                       "Consider full firmware upgrade instead of diff.",
            )
        logger.error(f"bsdiff4 error: {e}")
        raise HTTPException(status_code=500, detail=f"Diff generation failed: {str(e)}")

    patch_id = str(uuid.uuid4())
    patch_dir = os.path.join(STORAGE_PATH, "patches", req.model)
    os.makedirs(patch_dir, exist_ok=True)
    patch_filename = f"{req.source_version}_to_{req.target_version}_{patch_id}.patch")
    patch_file_path = os.path.join(patch_dir, patch_filename)

    async with aiofiles.open(patch_file_path, "wb") as f:
        await f.write(patch_data)

    compression_ratio = round(len(patch_data) / max(target_size), 1) * 100, 2)

    logger.info(
        f"Patch generated: {len(patch_data)} bytes, "
        f"compression ratio: {compression_ratio}%"
    )

    return DiffGenerateResponse(
        patch_id=patch_id,
        patch_file_path=patch_file_path,
        patch_size=len(patch_data),
        source_size=source_size,
        target_size=target_size,
        compression_ratio=compression_ratio,
        checksum_md5=_md5_file_chunked(patch_file_path),
        warning=warning,
    )

@app.post("/api/diff/apply", response_model=PatchApplyResponse)
async def apply_diff_patch(req: PatchApplyRequest):
    if not os.path.exists(req.source_firmware_path):
        raise HTTPException(status_code=404, detail="Source firmware file not found")
    if not os.path.exists(req.patch_file_path):
        raise HTTPException(status_code=404, detail="Patch file not found")

    try:
        with open(req.source_firmware_path, 'rb') as f:
            source_data = f.read()
        with open(req.patch_file_path, 'rb') as f:
            patch_data = f.read()
    except IOError as e:
        raise HTTPException(status_code=500, detail=f"File read error: {e}")

    try:
        loop = asyncio.get_event_loop()
        target_data = await loop.run_in_executor(
            _thread_pool,
            _run_bspatch_sync,
            source_data,
            patch_data,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"bsdiff4 patch apply error: {e}")

    output_dir = os.path.join(STORAGE_PATH, "reconstructed")
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"reconstructed_{uuid.uuid4()}.bin")

    async with aiofiles.open(output_path, "wb") as f:
        await f.write(target_data)

    checksum_verified = False
    if req.expected_checksum_sha256:
        actual_sha256 = _sha256_file_chunked(output_path)
        checksum_verified = actual_sha256 == req.expected_checksum_sha256

    return PatchApplyResponse(
        success=True,
        output_path=output_path,
        output_size=len(target_data),
        checksum_verified=checksum_verified,
    )

@app.get("/api/diff/info/{patch_file_path:path}")
async def get_patch_info(patch_file_path: str):
    full_path = os.path.join(STORAGE_PATH, patch_file_path) if not os.path.isabs(patch_file_path) else patch_file_path
    if not os.path.exists(full_path):
        raise HTTPException(status_code=404, detail="Patch file not found")

    file_size = os.path.getsize(full_path)

    return {
        "file_path": full_path,
        "file_size": file_size,
        "checksum_md5": _md5_file_chunked(full_path),
        "checksum_sha256": _sha256_file_chunked(full_path),
    }

@app.get("/api/diff/stats")
async def get_engine_stats():
    try:
        import psutil
        mem = psutil.virtual_memory()
        return {
            "total_memory_mb": round(mem.total / (1024 / 1024),
            "available_memory_mb": round(mem.available / (1024 / 1024),
            "used_memory_percent": mem.percent,
            "max_file_size_mb": MAX_FILE_SIZE_MB,
            "concurrent_tasks": MAX_CONCURRENT_TASKS,
            "pending_tasks": _processing_semaphore._value if hasattr(_processing_semaphore) else 0,
        }
    except ImportError:
        return {
            "error": "psutil not available",
            "max_file_size_mb": MAX_FILE_SIZE_MB,
        }
