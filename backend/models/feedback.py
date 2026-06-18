"""
反馈数据模型
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


def generate_feedback_id() -> str:
    return f"FB_{uuid.uuid4().hex[:12].upper()}"


class Feedback(BaseModel):
    """反馈"""
    feedback_id: str = Field(default_factory=generate_feedback_id)
    match_result_id: Optional[str] = Field(None, description="匹配结果ID")
    task_id: str = Field(..., description="关联任务ID")
    customer_product_name: str = Field(..., description="客户产品名称")
    matched_product_name: str = Field(..., description="匹配产品名称")
    match_score: float = Field(..., ge=0, le=100, description="匹配分数")
    verdict: Literal["correct", "incorrect", "partial"] = Field(..., description="正确性判断")
    comment: Optional[str] = Field(None, description="用户评价")
    rating: Optional[int] = Field(None, ge=1, le=5, description="评分 1-5")
    submitted_at: datetime = Field(default_factory=datetime.now)
    metadata: Optional[dict] = Field(default_factory=dict)


class FeedbackCreate(BaseModel):
    """创建反馈请求"""
    match_result_id: Optional[str] = None
    task_id: str
    customer_product_name: str
    matched_product_name: str
    match_score: float
    verdict: Literal["correct", "incorrect", "partial"]
    comment: Optional[str] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    metadata: Optional[dict] = None


class FeedbackResponse(BaseModel):
    """反馈响应"""
    success: bool
    feedback: Optional[Feedback] = None
    message: Optional[str] = None


class FeedbackStats(BaseModel):
    """反馈统计"""
    total_feedbacks: int
    correct_count: int
    incorrect_count: int
    partial_count: int
    accuracy: float
    avg_rating: Optional[float] = None
    rating_distribution: dict
    recent_trend: List[dict]


class FeedbackAnalysis(BaseModel):
    """反馈分析"""
    overall_accuracy: float
    accuracy_by_grade: dict
    common_mismatch_patterns: List[str]
    improvement_suggestions: List[str]
    data_quality: dict


class FeedbackExport(BaseModel):
    """反馈导出数据"""
    exported_at: datetime
    total_records: int
    records: List[dict]
    format: str = "json"


# ==================== P2-2: 抽取质量反馈专用模型 ====================

class ExtractionFeedback(BaseModel):
    """抽取质量反馈（针对 Excel 抽取阶段的反馈）

    与 Feedback（针对匹配阶段）不同，本模型聚焦于：
    - 抽取的产品数对不对
    - 技术参数是否完整
    - 用户提供的"真实"参数原文（用于规则学习）
    """
    feedback_id: str = Field(default_factory=generate_feedback_id)
    task_id: str = Field(..., description="抽取任务ID")
    parse_method: str = Field(..., description="使用的解析方法 (smart/ai/text)")
    source_filename: str = Field(..., description="源 Excel 文件名")
    product_name: str = Field(..., description="产品名")
    extracted_text: str = Field(..., description="系统抽取的技术参数")
    correct_text: Optional[str] = Field(None, description="用户提供的真实文本（用于 diff 学习）")
    is_correct: bool = Field(..., description="抽取是否正确")
    is_complete: bool = Field(True, description="抽取是否完整（无截断）")
    missing_fields: Optional[List[str]] = Field(default_factory=list, description="缺失字段列表")
    submitted_at: datetime = Field(default_factory=datetime.now)
    metadata: Optional[dict] = Field(default_factory=dict)


class ExtractionFeedbackCreate(BaseModel):
    """创建抽取反馈"""
    task_id: str
    parse_method: str
    source_filename: str
    product_name: str
    extracted_text: str
    correct_text: Optional[str] = None
    is_correct: bool
    is_complete: bool = True
    missing_fields: Optional[List[str]] = None


class ExtractionFeedbackResponse(BaseModel):
    """抽取反馈响应"""
    success: bool
    feedback: Optional[ExtractionFeedback] = None
    learned_patterns: Optional[List[str]] = Field(default_factory=list, description="本次学习到的模式")
    message: Optional[str] = None


class ExtractionRule(BaseModel):
    """学习到的抽取规则（P2-2 学习闭环的产物）

    当某类 Excel 模板被多次标记"抽取错误"时，自动生成规则：
    - prefer_method: 下次同类文件优先使用的解析方法
    - keyword_excludes: 排除关键词（产品分类误判时）
    - schema_overrides: 列映射覆盖
    """
    rule_id: str = Field(default_factory=generate_feedback_id)
    pattern_signature: str = Field(..., description="文件结构特征指纹（hash）")
    source_template: Optional[str] = Field(None, description="文件名模板（regex）")
    prefer_method: Literal["smart", "ai", "text"] = "text"
    confidence_boost: float = Field(0.0, ge=-1, le=1, description="置信度调整")
    feedback_count: int = Field(0, description="基于多少次反馈生成")
    last_updated: datetime = Field(default_factory=datetime.now)
    notes: Optional[str] = None