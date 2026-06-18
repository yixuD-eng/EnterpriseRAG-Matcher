"""
文件上传 API - 异步版本
"""
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form

from backend.config import config
from backend.services.upload_service import upload_service
from backend.utils.logger import setup_logger

logger = setup_logger("api.upload")
router = APIRouter()


@router.post("/excel")
async def upload_excel(
    file: UploadFile = File(...),
    parse_method: str = Form("smart"),
    ai_model: Optional[str] = Form(None),
):
    """上传 Excel 文件并创建解析任务（立即返回 task_id）"""
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {file_ext}",
        )

    if file.size and file.size > config.UPLOAD_MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大，最大支持 {config.UPLOAD_MAX_SIZE / 1024 / 1024}MB",
        )

    try:
        result = await upload_service.create_parse_task(
            file=file,
            parse_method=parse_method,
            ai_model=ai_model
        )
        return result
    except Exception as e:
        logger.error(f"创建解析任务失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}/status")
async def get_task_status(task_id: str):
    """获取任务状态"""
    status = upload_service.get_task_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail="任务不存在")
    return status


@router.get("/{task_id}/result")
async def get_task_result(task_id: str):
    """获取任务结果"""
    result = upload_service.get_task_result(task_id)
    if result is None:
        raise HTTPException(
            status_code=202,
            detail="任务仍在执行中，请稍后查询状态"
        )
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return result


@router.post("/text")
async def parse_text(text: str = Form(...), product_name: Optional[str] = Form(None)):
    """解析文本输入的客户需求"""
    try:
        result = upload_service.parse_text(text=text, product_name=product_name)
        return result
    except Exception as e:
        logger.error(f"文本解析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
