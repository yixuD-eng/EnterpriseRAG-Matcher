"""
客户需求模型
"""
from typing import Optional, List
from pydantic import BaseModel, Field


class CustomerRequirement(BaseModel):
    name: str = Field(..., description="客户产品名称")
    tech_params: str = Field(..., description="客户技术参数")
    quantity: Optional[int] = Field(None, description="数量")
    unit: Optional[str] = Field(None, description="单位")
    notes: Optional[str] = Field(None, description="备注")


class CustomerRequirementList(BaseModel):
    items: List[CustomerRequirement]
    total: int
    source: str = Field(..., description="数据来源: excel / text")
