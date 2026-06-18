"""
反馈 API
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from backend.models.feedback import (
    FeedbackCreate,
    FeedbackResponse,
    FeedbackStats,
    FeedbackAnalysis,
    FeedbackExport,
    ExtractionFeedbackCreate,
    ExtractionFeedbackResponse,
    ExtractionRule,
)
from backend.services.feedback_service import get_feedback_service
from backend.utils.logger import setup_logger

logger = setup_logger("api.feedback")
router = APIRouter()


# ==================== 匹配反馈 API（P1）====================

@router.post("/", response_model=FeedbackResponse)
async def submit_feedback(request: FeedbackCreate):
    """提交反馈"""
    try:
        service = get_feedback_service()
        feedback = service.submit_feedback(request)
        return FeedbackResponse(success=True, feedback=feedback, message="反馈提交成功")
    except Exception as e:
        logger.error(f"提交反馈失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats", response_model=FeedbackStats)
async def get_feedback_stats(
    hours: Optional[int] = Query(None, description="时间范围（小时）"),
):
    """获取反馈统计"""
    try:
        service = get_feedback_service()
        since = datetime.now() - timedelta(hours=hours) if hours else None
        stats = service.get_stats(since=since)
        return stats
    except Exception as e:
        logger.error(f"获取反馈统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/analysis", response_model=FeedbackAnalysis)
async def get_feedback_analysis():
    """获取反馈分析"""
    try:
        service = get_feedback_service()
        analysis = service.get_analysis()
        return analysis
    except Exception as e:
        logger.error(f"获取反馈分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/export", response_model=FeedbackExport)
async def export_training_data():
    """导出训练数据"""
    try:
        service = get_feedback_service()
        data = service.export_training_data()
        return data
    except Exception as e:
        logger.error(f"导出训练数据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== P2-2: 抽取质量反馈 API ====================

@router.post("/extraction", response_model=ExtractionFeedbackResponse)
async def submit_extraction_feedback(request: ExtractionFeedbackCreate):
    """P2-2: 提交 Excel 抽取阶段的质量反馈

    用于用户标记系统抽取结果"对不对 / 完不完整"。
    累积 3 次同 (parse_method, filename_pattern) 的负面反馈后，
    自动生成 ExtractionRule，下次同类文件自动切换解析方法。
    """
    try:
        service = get_feedback_service()
        response = service.submit_extraction_feedback(request)
        return response
    except Exception as e:
        logger.error(f"提交抽取反馈失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/extraction/recommend")
async def get_recommended_method(filename: str = Query(..., description="文件名")):
    """P2-2: 获取基于历史学习推荐的解析方法

    Returns:
        {
            "method": "smart|ai|text",
            "confidence_boost": 0.0~1.0,
            "matched_rule_id": "ER_xxx" | None
        }
    """
    try:
        service = get_feedback_service()
        method, boost = service.get_recommended_method(filename)
        # 查找匹配的规则
        from backend.services.feedback_service import _feedback_service  # noqa
        matched_rule_id = None
        template = service._extract_filename_template(filename)
        for rule in service._extraction_rules:
            if rule.source_template == template:
                matched_rule_id = rule.rule_id
                break
        return {
            "method": method,
            "confidence_boost": boost,
            "matched_rule_id": matched_rule_id,
        }
    except Exception as e:
        logger.error(f"获取推荐方法失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/extraction/rules", response_model=list[ExtractionRule])
async def list_extraction_rules():
    """P2-2: 列出所有学习到的抽取规则"""
    try:
        service = get_feedback_service()
        return service._extraction_rules
    except Exception as e:
        logger.error(f"列出抽取规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))