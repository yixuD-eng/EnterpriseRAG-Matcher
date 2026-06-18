"""
批量匹配数据模型
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


def generate_batch_id() -> str:
    return f"BATCH_{uuid.uuid4().hex[:12].upper()}"


class BatchMatchItem(BaseModel):
    """批量匹配项"""
    customer_product_name: str = Field(..., description="客户产品名称")
    customer_tech_params: str = Field(..., description="客户技术参数")
    metadata: Optional[dict] = Field(default=None, description="附加元数据")


class BatchMatchRequest(BaseModel):
    """批量匹配请求"""
    items: List[BatchMatchItem] = Field(..., description="待匹配的客户需求列表")
    keyword_weight: float = Field(0.33, ge=0, le=1)
    semantic_weight: float = Field(0.33, ge=0, le=1)
    llm_weight: float = Field(0.34, ge=0, le=1)
    threshold: float = Field(40.0, ge=0, le=100)
    llm_model: Literal["1.5B", "3B", "7B"] = Field("1.5B")


class BatchMatchResultItem(BaseModel):
    """批量匹配结果项"""
    customer_product_name: str
    customer_tech_params: str
    matched_product_name: Optional[str] = None
    matched_model: Optional[str] = None
    matched_brand: Optional[str] = None
    matched_tech_params: Optional[str] = None
    match_score: Optional[float] = Field(None, ge=0, le=100)
    match_grade: Optional[Literal["high", "medium", "low"]] = None
    match_basis: Optional[str] = None
    status: Literal["matched", "no_match", "failed"] = "matched"


class BatchMatchResponse(BaseModel):
    """批量匹配响应"""
    batch_id: str = Field(default_factory=generate_batch_id)
    status: str = Field(default="pending")
    total: int
    created_at: datetime = Field(default_factory=datetime.now)


class BatchMatchStatus(BaseModel):
    """批量匹配状态"""
    batch_id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    progress: float = Field(0, ge=0, le=100)
    completed: int
    total: int
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class BatchMatchResult(BaseModel):
    """批量匹配结果"""
    batch_id: str
    results: List[BatchMatchResultItem]
    summary: "BatchMatchSummary"
    created_at: datetime


class BatchMatchSummary(BaseModel):
    """批量匹配摘要"""
    total_items: int
    matched_count: int
    unmatched_count: int
    failed_count: int
    match_rate: float
    avg_score: Optional[float] = None
    high_match_count: int
    medium_match_count: int
    low_match_count: int


class ComparisonReport(BaseModel):
    """对比分析报告"""
    batch_id: str
    generated_at: datetime = Field(default_factory=datetime.now)
    overview: "ComparisonOverview"
    insights: List["ComparisonInsight"]
    recommendations: List["ComparisonRecommendation"]


class ComparisonOverview(BaseModel):
    """对比概览"""
    total_requirements: int
    total_products_matched: int
    unique_products_matched: int
    avg_match_score: float
    match_quality_distribution: dict


class ComparisonInsight(BaseModel):
    """对比洞察"""
    insight_type: Literal["pattern", "gap", "opportunity", "risk"]
    title: str
    description: str
    affected_items: List[str] = Field(default_factory=list)


class ComparisonRecommendation(BaseModel):
    """对比建议"""
    recommendation_type: Literal["product", "matching", "category"]
    title: str
    description: str
    priority: Literal["high", "medium", "low"]
    expected_impact: Optional[str] = None