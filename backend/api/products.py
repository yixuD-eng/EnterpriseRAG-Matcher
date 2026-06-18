"""
产品管理 API
"""
import os
import tempfile
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form

from backend.models.product import Product, ProductCreate, ProductUpdate, ProductList
from backend.services.product_service import ProductService
from backend.core.excel_parser import ExcelParser
from backend.utils.logger import setup_logger

logger = setup_logger("api.products")
router = APIRouter()
product_service = ProductService()
excel_parser = ExcelParser()


@router.get("/", response_model=ProductList)
async def list_products(
    category: Optional[str] = Query(None),
    brand: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """获取产品列表"""
    try:
        items = product_service.list_products(category=category, brand=brand, skip=skip, limit=limit)
        total = product_service.count_products(category=category, brand=brand)
        return ProductList(items=items, total=total, skip=skip, limit=limit)
    except Exception as e:
        logger.error(f"获取产品列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/", response_model=Product)
async def create_product(product: ProductCreate):
    """创建新产品"""
    try:
        return product_service.create_product(product)
    except Exception as e:
        logger.error(f"创建产品失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import-excel")
async def import_products_excel(
    file: UploadFile = File(...),
    parse_method: str = Form("smart"),
):
    """批量导入产品（通过 Excel 文件）"""
    file_ext = os.path.splitext(file.filename or "")[-1].lower()
    if file_ext not in {".xlsx", ".xls"}:
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 或 .xls 文件")

    with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        logger.info(f"导入产品 Excel: {file.filename}, 方法: {parse_method}")

        if parse_method == "ai":
            # AI 解析暂用智能解析代替
            products = excel_parser.parse_company_product(tmp_path)
        else:
            products = excel_parser.parse_company_product(tmp_path)

        if not products:
            return {
                "success": True,
                "filename": file.filename,
                "imported": 0,
                "message": "未解析到产品数据，请检查文件格式",
            }

        # 批量导入
        count = product_service.bulk_import(products)

        return {
            "success": True,
            "filename": file.filename,
            "imported": count,
            "total": len(products),
            "message": f"成功导入 {count} 个产品",
        }
    except Exception as e:
        logger.error(f"导入产品失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.post("/batch-delete")
async def batch_delete_products(product_ids: list[str]):
    """批量删除产品"""
    try:
        deleted_count = 0
        for product_id in product_ids:
            if product_service.delete_product(product_id):
                deleted_count += 1
        return {
            "success": True,
            "deleted": deleted_count,
            "total": len(product_ids),
            "message": f"成功删除 {deleted_count} 个产品",
        }
    except Exception as e:
        logger.error(f"批量删除产品失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{product_id}", response_model=Product)
async def get_product(product_id: str):
    """获取单个产品详情"""
    product = product_service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="产品不存在")
    return product


@router.put("/{product_id}", response_model=Product)
async def update_product(product_id: str, product: ProductUpdate):
    """更新产品"""
    try:
        updated = product_service.update_product(product_id, product)
        if not updated:
            raise HTTPException(status_code=404, detail="产品不存在")
        return updated
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新产品失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{product_id}")
async def delete_product(product_id: str):
    """删除产品"""
    try:
        success = product_service.delete_product(product_id)
        if not success:
            raise HTTPException(status_code=404, detail="产品不存在")
        return {"message": "删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除产品失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/resync-vectors")
async def resync_vectors():
    """重新同步所有产品到向量库"""
    try:
        result = product_service.resync_all_to_vector_store()
        return {
            "success": True,
            "total": result["total"],
            "synced": result["synced"],
            "failed": result["failed"],
            "message": f"同步完成: {result['synced']}/{result['total']} 成功",
        }
    except Exception as e:
        logger.error(f"重新同步向量库失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
