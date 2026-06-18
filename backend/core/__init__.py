"""
Embedding 模型封装 (BGE-large-zh-v1.5)
"""
import numpy as np
from typing import List, Union
from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("embedding")

# 全局模型实例
_model = None


def get_embedding_model():
    """获取或加载 Embedding 模型"""
    global _model
    if _model is None:
        from flag_embedding import BGEM3FlagModel
        logger.info(f"加载 Embedding 模型: {config.EMBEDDING_MODEL}")
        _model = BGEM3FlagModel(
            config.EMBEDDING_MODEL,
            use_fp16=True,
            devices="cuda" if _check_cuda() else "cpu",
        )
        logger.info("Embedding 模型加载完成")
    return _model


def _check_cuda() -> bool:
    """检查 CUDA 是否可用"""
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


class BGEEmbedder:
    """BGE Embedding 向量化器"""

    def __init__(
        self,
        model_name: str = None,
        dimension: int = None,
        max_length: int = None,
    ):
        self.model_name = model_name or config.EMBEDDING_MODEL
        self.dimension = dimension or config.EMBEDDING_DIMENSION
        self.max_length = max_length or config.EMBEDDING_MAX_LENGTH
        self._model = None

    @property
    def model(self):
        if self._model is None:
            self._model = get_embedding_model()
        return self._model

    def encode(self, texts: Union[str, List[str]]) -> np.ndarray:
        """
        批量向量化

        Args:
            texts: 单个文本或文本列表

        Returns:
            numpy array, shape: (n, dimension)
        """
        if isinstance(texts, str):
            texts = [texts]

        logger.debug(f"向量化 {len(texts)} 条文本")
        result = self.model.encode(
            texts,
            batch_size=config.EMBEDDING_BATCH_SIZE,
            max_length=self.max_length,
        )
        return result["dense_vecs"]

    def encode_single(self, text: str) -> np.ndarray:
        """单条向量化"""
        return self.encode([text])[0]

    def encode_for_search(self, query: str) -> np.ndarray:
        """搜索 query 向量化（与 encode 等效）"""
        return self.encode_single(query)


# 便捷函数
_embedder = None


def get_embedder() -> BGEEmbedder:
    global _embedder
    if _embedder is None:
        _embedder = BGEEmbedder()
    return _embedder


def encode_texts(texts: Union[str, List[str]]) -> np.ndarray:
    """便捷函数：对文本进行向量化"""
    return get_embedder().encode(texts)
