"""
API 路由汇总
"""
from fastapi import APIRouter

from backend.api import products, matching, upload, vector_store, monitoring, explainability, batch_matching, category_rules, feedback

router = APIRouter()

router.include_router(products.router, prefix="/products", tags=["产品管理"])
router.include_router(matching.router, prefix="/matching", tags=["匹配服务"])
router.include_router(upload.router, prefix="/upload", tags=["文件上传"])
router.include_router(vector_store.router, prefix="/vector-store", tags=["向量库管理"])
router.include_router(monitoring.router, prefix="/monitoring", tags=["系统监控"])
router.include_router(explainability.router, prefix="/explain", tags=["可解释性"])
router.include_router(batch_matching.router, prefix="/batch", tags=["批量匹配"])
router.include_router(category_rules.router, prefix="/category-rules", tags=["类别规则"])
router.include_router(feedback.router, prefix="/feedback", tags=["反馈管理"])
