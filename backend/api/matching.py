"""
匹配服务 API
"""
from typing import Optional
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.models.matching import MatchingRequest, MatchingResponse, MatchingStatus, MatchingResult
from backend.services.matching_service import MatchingService
from backend.utils.logger import setup_logger

logger = setup_logger("api.matching")
router = APIRouter()
matching_service = MatchingService()


@router.post("/", response_model=MatchingResponse)
async def create_matching_task(request: MatchingRequest):
    """创建匹配任务"""
    try:
        task = matching_service.create_task(request)
        return task
    except Exception as e:
        logger.error(f"创建匹配任务失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}", response_model=MatchingStatus)
async def get_matching_status(task_id: str):
    """获取匹配任务状态"""
    status = matching_service.get_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail="任务不存在")
    return status


@router.get("/{task_id}/results", response_model=list[MatchingResult])
async def get_matching_results(task_id: str, min_score: Optional[float] = Query(None, ge=0, le=100)):
    """获取匹配结果"""
    results = matching_service.get_results(task_id, min_score=min_score)
    return results


@router.post("/{task_id}/cancel")
async def cancel_matching_task(task_id: str):
    """取消匹配任务"""
    try:
        success = matching_service.cancel_task(task_id)
        if not success:
            raise HTTPException(status_code=400, detail="任务无法取消")
        return {"status": "cancelled"}
    except Exception as e:
        logger.error(f"取消匹配任务失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}/report")
async def download_matching_report(task_id: str):
    """下载匹配结果Excel报告"""
    report_path = matching_service.get_report_path(task_id)
    if not report_path:
        raise HTTPException(status_code=404, detail="报告不存在或任务未完成")
    path = Path(report_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="报告文件不存在")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"匹配结果_{task_id}.xlsx",
    )