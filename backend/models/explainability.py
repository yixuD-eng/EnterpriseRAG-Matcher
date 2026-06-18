"""
可解释性数据模型
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class MatchPointType(str):
    EXACT = "exact"
    SEMANTIC = "semantic"
    KEYWORD = "keyword"
    INFERRED = "inferred"


class MatchPoint(BaseModel):
    """匹配点"""
    point_type: Literal["exact", "semantic", "keyword", "inferred"] = Field(..., description="匹配类型")
    description: str = Field(..., description="匹配点描述")
    customer_value: str = Field(..., description="客户需求值")
    product_value: str = Field(..., description="产品值")
    relevance_score: float = Field(..., ge=0, le=100, description="相关性分数")


class DifferencePoint(BaseModel):
    """差异点"""
    aspect: str = Field(..., description="方面")
    customer_requirement: str = Field(..., description="客户需求")
    product_capability: str = Field(..., description="产品能力")
    severity: Literal["critical", "major", "minor"] = Field(..., description="严重程度")


class ParameterComparison(BaseModel):
    """参数对比"""
    parameter_name: str = Field(..., description="参数名称")
    customer_value: str = Field(..., description="客户要求值")
    product_value: str = Field(..., description="产品值")
    match_status: Literal["exact", "similar", "missing", "exceeded"] = Field(..., description="匹配状态")


class ExplanationResult(BaseModel):
    """可解释性结果"""
    match_score: float = Field(..., ge=0, le=100, description="匹配分数")
    confidence: Literal["high", "medium", "low"] = Field(..., description="置信度")
    summary: str = Field(..., description="一句话总结")
    matched_points: List[MatchPoint] = Field(default_factory=list, description="匹配点列表")
    difference_points: List[DifferencePoint] = Field(default_factory=list, description="差异点列表")
    parameter_comparisons: List[ParameterComparison] = Field(default_factory=list, description="参数对比列表")
    reasoning_chain: List[str] = Field(default_factory=list, description="推理链")


class ExplainabilityRequest(BaseModel):
    """可解释性请求"""
    customer_requirement: str = Field(..., description="客户需求文本")
    product_description: str = Field(..., description="产品描述文本")
    match_score: Optional[float] = Field(None, ge=0, le=100, description="匹配分数（如果有）")
    match_grade: Optional[Literal["high", "medium", "low"]] = Field(None, description="匹配等级")
    llm_model: Optional[Literal["1.5B", "3B", "7B"]] = Field("1.5B", description="LLM 模型大小")


class ExplainabilityResponse(BaseModel):
    """可解释性响应"""
    success: bool = Field(..., description="是否成功")
    result: Optional[ExplanationResult] = Field(None, description="解释结果")
    error: Optional[str] = Field(None, description="错误信息")