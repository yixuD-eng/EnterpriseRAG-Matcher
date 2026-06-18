"""
向量库管理 API
"""
from fastapi import APIRouter, HTTPException

from backend.core.vector_store import get_vector_store
from backend.utils.logger import setup_logger

logger = setup_logger("api.vector_store")
router = APIRouter()


@router.get("/stats")
async def get_vector_stats():
    """获取向量库统计信息"""
    try:
        store = get_vector_store()
        count = store.count()
        return {
            "count": count,
            "collection_name": store.collection_name,
        }
    except Exception as e:
        logger.error(f"获取向量库统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
async def list_vectors(limit: int = 100, offset: int = 0):
    """获取向量列表"""
    try:
        store = get_vector_store()
        count = store.count()

        # 获取所有向量
        results = store.collection.get(
            ids=None,
            include=["metadatas", "documents"]
        )

        items = []
        for i, vector_id in enumerate(results.get("ids", [])):
            items.append({
                "id": vector_id,
                "document": results["documents"][i] if results["documents"] else "",
                "metadata": results["metadatas"][i] if results["metadatas"] else {},
            })

        return {
            "total": count,
            "items": items[offset:offset + limit],
            "limit": limit,
            "offset": offset,
        }
    except Exception as e:
        logger.error(f"获取向量列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/clear")
async def clear_vectors():
    """清空向量库"""
    try:
        store = get_vector_store()
        store.clear()
        return {"message": "向量库已清空"}
    except Exception as e:
        logger.error(f"清空向量库失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))