"""
产品数据模型
"""
from typing import Optional, List
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


def generate_product_id() -> str:
    return f"PROD_{uuid.uuid4().hex[:12].upper()}"


class ProductBase(BaseModel):
    name: str = Field(..., description="产品名称")
    brand: Optional[str] = Field(None, description="品牌")
    model: Optional[str] = Field(None, description="型号")
    category: Optional[str] = Field(None, description="产品分类")
    tech_params: str = Field(..., description="技术参数")
    unit: Optional[str] = Field(None, description="单位")
    market_price: Optional[float] = Field(None, description="市场价")
    channel_price: Optional[float] = Field(None, description="渠道价")


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    category: Optional[str] = None
    tech_params: Optional[str] = None
    unit: Optional[str] = None
    market_price: Optional[float] = None
    channel_price: Optional[float] = None


class Product(ProductBase):
    id: str = Field(default_factory=generate_product_id)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    class Config:
        from_attributes = True


class ProductList(BaseModel):
    items: List[Product]
    total: int
    skip: int
    limit: int
