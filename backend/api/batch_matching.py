"""
批量匹配 API
"""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.models.batch_matching import (
    BatchMatchRequest,
    BatchMatchResponse,
    BatchMatchStatus,
    BatchMatchResult,
    ComparisonReport,
)
from backend.services.batch_matching_service import get_batch_matching_service
from backend.utils.logger import setup_logger
import json

logger = setup_logger("api.batch_matching")
router = APIRouter()


class CancelResponse(BaseModel):
    status: str
    message: str


@router.post("/batch", response_model=BatchMatchResponse)
async def create_batch_matching(request: BatchMatchRequest):
    """创建批量匹配任务"""
    try:
        service = get_batch_matching_service()
        result = service.create_batch_task(request)
        return result
    except Exception as e:
        logger.error(f"创建批量匹配任务失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{batch_id}", response_model=BatchMatchStatus)
async def get_batch_status(batch_id: str):
    """获取批量匹配状态"""
    service = get_batch_matching_service()
    status = service.get_batch_status(batch_id)
    if not status:
        raise HTTPException(status_code=404, detail="批量任务不存在")
    return status


@router.get("/{batch_id}/results", response_model=BatchMatchResult)
async def get_batch_results(batch_id: str):
    """获取批量匹配结果"""
    service = get_batch_matching_service()
    results = service.get_batch_results(batch_id)
    if not results:
        raise HTTPException(status_code=404, detail="批量任务不存在或未完成")
    return results


@router.post("/{batch_id}/compare", response_model=ComparisonReport)
async def generate_comparison_report(batch_id: str):
    """生成对比分析报告"""
    service = get_batch_matching_service()
    report = service.generate_comparison_report(batch_id)
    if not report:
        raise HTTPException(status_code=404, detail="批量任务不存在或结果不可用")
    return report


@router.post("/{batch_id}/cancel", response_model=CancelResponse)
async def cancel_batch_task(batch_id: str):
    """取消批量匹配任务"""
    service = get_batch_matching_service()
    success = service.cancel_batch_task(batch_id)
    if not success:
        raise HTTPException(status_code=400, detail="任务无法取消")
    return CancelResponse(status="cancelled", message="任务已取消")