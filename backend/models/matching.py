"""
匹配结果模型
"""
from typing import Optional, List, Literal
from pydantic import BaseModel, Field
from datetime import datetime
import uuid

from backend.models.customer_requirement import CustomerRequirement


def generate_task_id() -> str:
    return f"TASK_{uuid.uuid4().hex[:12].upper()}"


class MatchingRequest(BaseModel):
    customer_requirements: List[CustomerRequirement] = Field(..., description="客户需求列表")
    keyword_weight: float = Field(0.33, ge=0, le=1)
    semantic_weight: float = Field(0.33, ge=0, le=1)
    llm_weight: float = Field(0.34, ge=0, le=1)
    threshold: float = Field(40.0, ge=0, le=100)
    llm_model: Literal["1.5B", "3B", "7B"] = Field("1.5B")


class MatchingResponse(BaseModel):
    task_id: str = Field(default_factory=generate_task_id)
    status: str = Field(default="pending")
    total: int
    created_at: datetime = Field(default_factory=datetime.now)


class MatchingStatus(BaseModel):
    task_id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    progress: float = Field(0, ge=0, le=100)
    completed: int
    total: int
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class MatchingResult(BaseModel):
    customer_product_name: str
    customer_tech_params: str
    matched_product_name: str
    matched_model: Optional[str] = None
    matched_brand: Optional[str] = None
    matched_tech_params: str
    match_score: float = Field(..., ge=0, le=100)
    match_grade: Literal["high", "medium", "low"] = Field(...)
    match_basis: str = Field(...)
    matched_product_id: Optional[str] = None
