"""
Chroma 向量数据库封装
"""
import numpy as np
from typing import List, Optional, Dict, Any
import chromadb
from chromadb.config import Settings

from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("vector_store")

# 全局 client 实例
_client = None


def get_chroma_client() -> chromadb.PersistentClient:
    """获取或创建 Chroma 客户端"""
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=config.CHROMA_PERSIST_DIRECTORY,
            settings=Settings(anonymized_telemetry=False),
        )
        logger.info(f"Chroma 客户端已连接: {config.CHROMA_PERSIST_DIRECTORY}")
    return _client


class ChromaVectorStore:
    """Chroma 向量存储"""

    def __init__(
        self,
        collection_name: str = None,
        persist_directory: str = None,
    ):
        self.persist_directory = persist_directory or config.CHROMA_PERSIST_DIRECTORY
        self.collection_name = collection_name or config.CHROMA_COLLECTION_NAME
        self._client = None
        self._collection = None

    @property
    def client(self) -> chromadb.PersistentClient:
        if self._client is None:
            self._client = get_chroma_client()
        return self._client

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"dimension": config.EMBEDDING_DIMENSION},
            )
            logger.info(f"Collection 已就绪: {self.collection_name}")
        return self._collection

    def add_product(self, product_id: str, text: str, embedding: np.ndarray, metadata: Dict[str, Any] = None):
        """
        添加产品向量

        Args:
            product_id: 产品 ID
            text: 产品文本（用于展示）
            embedding: 向量 (1024,)
            metadata: 元数据
        """
        if embedding.shape != (config.EMBEDDING_DIMENSION,):
            raise ValueError(f"向量维度错误: 期望 {config.EMBEDDING_DIMENSION}, 实际 {embedding.shape}")

        self.collection.add(
            ids=[product_id],
            embeddings=[embedding.tolist()],
            documents=[text],
            metadatas=[metadata or {}],
        )
        logger.debug(f"添加向量: {product_id}")

    def search(
        self,
        query_embedding: np.ndarray,
        n_results: int = 10,
        where: Dict = None,
        include: List[str] = ["metadatas", "documents", "distances"],
    ) -> Dict[str, Any]:
        """
        向量相似度搜索

        Args:
            query_embedding: 查询向量 (1024,)
            n_results: 返回数量
            where: 过滤条件
            include: 返回字段

        Returns:
            包含 ids, distances, metadatas, documents 的字典
        """
        if query_embedding.shape != (config.EMBEDDING_DIMENSION,):
            raise ValueError(f"查询向量维度错误: 期望 {config.EMBEDDING_DIMENSION}, 实际 {query_embedding.shape}")

        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=n_results,
            where=where,
            include=include,
        )
        logger.debug(f"搜索完成，返回 {len(results.get('ids', [[]])[0])} 条结果")
        return results

    def get_product(self, product_id: str) -> Optional[Dict]:
        """根据 ID 获取产品"""
        results = self.collection.get(ids=[product_id], include=["metadatas", "documents"])
        if results["ids"] and results["ids"][0]:
            return {
                "id": results["ids"][0],
                "document": results["documents"][0],
                "metadata": results["metadatas"][0],
            }
        return None

    def delete_product(self, product_id: str):
        """删除产品"""
        self.collection.delete(ids=[product_id])
        logger.debug(f"删除向量: {product_id}")

    def count(self) -> int:
        """获取向量总数"""
        return self.collection.count()

    def clear(self):
        """清空所有向量"""
        self.client.delete_collection(self.collection_name)
        self._collection = None
        logger.warning("Collection 已清空")


# 便捷函数
_store = None


def get_vector_store() -> ChromaVectorStore:
    global _store
    if _store is None:
        _store = ChromaVectorStore()
    return _store
