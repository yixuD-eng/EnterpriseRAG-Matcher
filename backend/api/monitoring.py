"""
监控 API 端点
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel

from backend.monitoring.metrics_collector import get_metrics_collector
from backend.monitoring.health_checker import get_health_checker
from backend.utils.logger import setup_logger

logger = setup_logger("api.monitoring")
router = APIRouter()


class MonitoringStatsResponse(BaseModel):
    """监控统计响应"""
    api: dict
    tasks: dict
    generated_at: str


class ApiStatsResponse(BaseModel):
    """API 统计响应"""
    total_calls: int
    total_errors: int
    error_rate: float
    avg_duration_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    endpoints: dict
    recent_calls: list


class TaskStatsResponse(BaseModel):
    """任务统计响应"""
    total_tasks: int
    completed: int
    failed: int
    cancelled: int
    success_rate: float
    avg_duration_ms: float
    task_types: dict
    recent_tasks: list


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    timestamp: float
    components: dict


class ApiHistoryResponse(BaseModel):
    """API 历史响应"""
    records: list
    total: int


@router.get("/stats", response_model=MonitoringStatsResponse)
async def get_all_stats():
    """获取所有监控统计"""
    try:
        collector = get_metrics_collector()
        stats = collector.get_all_stats()
        return MonitoringStatsResponse(
            api=stats["api"],
            tasks=stats["tasks"],
            generated_at=stats["generated_at"],
        )
    except Exception as e:
        logger.error(f"获取监控统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats/api", response_model=ApiStatsResponse)
async def get_api_stats(
    hours: Optional[int] = Query(None, description="时间范围（小时）"),
):
    """获取 API 调用统计"""
    try:
        collector = get_metrics_collector()
        since = datetime.now() - timedelta(hours=hours) if hours else None
        stats = collector.get_api_stats(since=since)
        return ApiStatsResponse(**stats)
    except Exception as e:
        logger.error(f"获取 API 统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats/tasks", response_model=TaskStatsResponse)
async def get_task_stats(
    hours: Optional[int] = Query(None, description="时间范围（小时）"),
):
    """获取任务执行统计"""
    try:
        collector = get_metrics_collector()
        since = datetime.now() - timedelta(hours=hours) if hours else None
        stats = collector.get_task_stats(since=since)
        return TaskStatsResponse(**stats)
    except Exception as e:
        logger.error(f"获取任务统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health", response_model=HealthResponse)
async def get_health():
    """系统健康检查"""
    try:
        checker = get_health_checker()
        result = checker.check_all()
        return HealthResponse(**result)
    except Exception as e:
        logger.error(f"健康检查失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/api", response_model=ApiHistoryResponse)
async def get_api_history(
    endpoint: Optional[str] = Query(None, description="API 端点过滤"),
    hours: Optional[int] = Query(None, description="时间范围（小时）"),
    limit: int = Query(1000, ge=1, le=10000, description="返回记录数"),
):
    """获取 API 调用历史"""
    try:
        collector = get_metrics_collector()
        since = datetime.now() - timedelta(hours=hours) if hours else None
        records = collector.get_api_history(endpoint=endpoint, since=since, limit=limit)
        return ApiHistoryResponse(
            records=records,
            total=len(records),
        )
    except Exception as e:
        logger.error(f"获取 API 历史失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))