"""
类别规则数据模型
"""
from typing import List, Optional, Dict, Literal
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


def generate_rule_id() -> str:
    return f"RULE_{uuid.uuid4().hex[:8].upper()}"


class MatchingWeights(BaseModel):
    """匹配权重配置"""
    keyword_weight: float = Field(0.33, ge=0, le=1)
    semantic_weight: float = Field(0.33, ge=0, le=1)
    llm_weight: float = Field(0.34, ge=0, le=1)


class ThresholdConfig(BaseModel):
    """阈值配置"""
    high_threshold: float = Field(70.0, ge=0, le=100, description="高匹配阈值")
    medium_threshold: float = Field(40.0, ge=0, le=100, description="中匹配阈值")


class CategoryRule(BaseModel):
    """类别匹配规则"""
    rule_id: str = Field(default_factory=generate_rule_id)
    category: str = Field(..., description="产品类别")
    description: Optional[str] = Field(None, description="规则描述")
    weights: MatchingWeights = Field(default_factory=MatchingWeights)
    thresholds: ThresholdConfig = Field(default_factory=ThresholdConfig)
    keyword_boost: List[str] = Field(default_factory=list, description="关键词 boost 列表")
    exclude_keywords: List[str] = Field(default_factory=list, description="排除关键词")
    is_active: bool = Field(True, description="是否激活")
    priority: int = Field(0, ge=0, description="优先级，数字越大优先级越高")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class CategoryRuleList(BaseModel):
    """类别规则列表"""
    rules: List[CategoryRule]
    total: int


class CategoryRuleCreate(BaseModel):
    """创建类别规则请求"""
    category: str = Field(..., description="产品类别")
    description: Optional[str] = Field(None, description="规则描述")
    weights: Optional[MatchingWeights] = Field(None, description="匹配权重")
    thresholds: Optional[ThresholdConfig] = Field(None, description="阈值配置")
    keyword_boost: Optional[List[str]] = Field(None, description="关键词 boost")
    exclude_keywords: Optional[List[str]] = Field(None, description="排除关键词")
    priority: Optional[int] = Field(0, description="优先级")


class CategoryRuleUpdate(BaseModel):
    """更新类别规则请求"""
    description: Optional[str] = Field(None)
    weights: Optional[MatchingWeights] = Field(None)
    thresholds: Optional[ThresholdConfig] = Field(None)
    keyword_boost: Optional[List[str]] = Field(None)
    exclude_keywords: Optional[List[str]] = Field(None)
    is_active: Optional[bool] = Field(None)
    priority: Optional[int] = Field(None)


class CategoryRuleResponse(BaseModel):
    """类别规则响应"""
    success: bool
    rule: Optional[CategoryRule] = None
    message: Optional[str] = None


class ActivateRuleResponse(BaseModel):
    """激活规则响应"""
    success: bool
    rule_id: str
    is_active: bool
    message: str