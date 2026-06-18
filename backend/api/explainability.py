"""
可解释性 API
"""
from fastapi import APIRouter, HTTPException

from backend.models.explainability import (
    ExplainabilityRequest,
    ExplainabilityResponse,
    ExplanationResult,
)
from backend.core.explainer import get_explainer
from backend.utils.logger import setup_logger

logger = setup_logger("api.explainability")
router = APIRouter()


@router.post("/explain", response_model=ExplainabilityResponse)
async def explain_match(request: ExplainabilityRequest):
    """解释匹配结果"""
    try:
        explainer = get_explainer(llm_model_size=request.llm_model or "1.5B")

        result = explainer.explain(
            customer_req_text=request.customer_requirement,
            product_desc_text=request.product_description,
            match_score=request.match_score,
            match_grade=request.match_grade,
        )

        return ExplainabilityResponse(
            success=True,
            result=result,
        )
    except Exception as e:
        logger.error(f"生成解释失败: {e}")
        return ExplainabilityResponse(
            success=False,
            result=None,
            error=str(e),
        )