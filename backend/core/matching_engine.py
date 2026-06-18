"""
匹配引擎 - 三级匹配策略
"""
import re
from typing import List, Dict, Tuple, Optional, Literal, Any
import numpy as np

from backend.core.embedding import get_embedder, encode_texts
from backend.core.vector_store import get_vector_store
from backend.models.customer_requirement import CustomerRequirement
from backend.models.product import Product
from backend.models.matching import MatchingResult
from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("matching_engine")


class MatchingEngine:
    """匹配引擎 - 实现关键词+语义+LLM三级匹配"""

    def __init__(
        self,
        keyword_weight: float = None,
        semantic_weight: float = None,
        llm_weight: float = None,
        threshold: float = None,
        llm_model_size: Literal["1.5B", "3B", "7B"] = None,
    ):
        self.keyword_weight = keyword_weight or config.MATCHING_KEYWORD_WEIGHT
        self.semantic_weight = semantic_weight or config.MATCHING_SEMANTIC_WEIGHT
        self.llm_weight = llm_weight or config.MATCHING_LLM_WEIGHT
        self.threshold = threshold or config.MATCHING_THRESHOLD_LOW
        self.llm_model_size = llm_model_size or "1.5B"

        # 归一化权重
        total = self.keyword_weight + self.semantic_weight + self.llm_weight
        if abs(total - 1.0) > 0.01:
            factor = 1.0 / total
            self.keyword_weight *= factor
            self.semantic_weight *= factor
            self.llm_weight *= factor

        self._embedder = None
        self._vector_store = None
        self._llm_judger = None

    @property
    def embedder(self):
        if self._embedder is None:
            self._embedder = get_embedder()
        return self._embedder

    @property
    def vector_store(self):
        if self._vector_store is None:
            self._vector_store = get_vector_store()
        return self._vector_store

    def match(self, customer_req: CustomerRequirement) -> Optional[MatchingResult]:
        """
        执行匹配

        Args:
            customer_req: 客户需求

        Returns:
            匹配结果，如果没有匹配返回 None
        """
        # Step 1: 向量语义搜索（获取候选）
        candidates = self._semantic_search(customer_req)

        if not candidates:
            logger.warning(f"无候选产品: {customer_req.name}")
            return None

        # Step 2: 关键词匹配打分
        keyword_scores = self._keyword_match(customer_req, candidates)

        # Step 3: 语义相似度打分
        semantic_scores = self._semantic_similarity(customer_req, candidates)

        # Step 4: 综合评分
        best_idx = self._get_best_candidate(keyword_scores, semantic_scores)
        if best_idx is None:
            return None

        best_candidate = candidates[best_idx]

        # Step 4.5: LLM 判读
        llm_result = self._llm_judge(customer_req, best_candidate)
        llm_score = llm_result.get("score") if llm_result else None
        llm_reason = llm_result.get("reason", "") if llm_result else ""

        final_score = self._calculate_final_score(
            keyword_scores[best_idx],
            semantic_scores[best_idx],
            llm_score,
        )

        # 低于阈值则不匹配
        if final_score < self.threshold:
            logger.info(f"匹配度低于阈值: {final_score:.1f}% < {self.threshold}%")
            return None

        # Step 5: 生成匹配依据
        match_basis = self._generate_match_basis(
            customer_req,
            best_candidate,
            keyword_scores[best_idx],
            semantic_scores[best_idx],
            llm_score,
            llm_reason,
        )

        return MatchingResult(
            customer_product_name=customer_req.name,
            customer_tech_params=customer_req.tech_params,
            matched_product_name=best_candidate.name,
            matched_model=best_candidate.model,
            matched_brand=best_candidate.brand,
            matched_tech_params=best_candidate.tech_params,
            match_score=final_score,
            match_grade=self._score_to_grade(final_score),
            match_basis=match_basis,
            matched_product_id=best_candidate.id,
        )

    def _semantic_search(self, customer_req: CustomerRequirement, top_k: int = 20) -> List[Product]:
        """向量语义搜索获取候选"""
        query_text = f"{customer_req.name}。{customer_req.tech_params}"
        query_embedding = self.embedder.encode_single(query_text)

        results = self.vector_store.search(
            query_embedding=query_embedding,
            n_results=top_k,
        )

        candidates = []
        if results["ids"] and results["ids"][0]:
            for i, prod_id in enumerate(results["ids"][0]):
                candidates.append(
                    Product(
                        id=prod_id,
                        name=results["metadatas"][0][i].get("name", ""),
                        brand=results["metadatas"][0][i].get("brand"),
                        model=results["metadatas"][0][i].get("model"),
                        tech_params=results["documents"][0][i],
                    )
                )

        return candidates

    def _keyword_match(self, customer_req: CustomerRequirement, candidates: List[Product]) -> List[float]:
        """关键词匹配"""
        scores = []
        customer_keywords = self._extract_keywords(customer_req.tech_params)

        for candidate in candidates:
            candidate_keywords = self._extract_keywords(candidate.tech_params)
            score = self._calculate_keyword_score(customer_keywords, candidate_keywords)
            scores.append(score)

        return scores

    def _extract_keywords(self, text: str) -> set:
        """提取关键词"""
        # 提取关键规格指标（数字+单位、特殊符号标记的参数）
        patterns = [
            r'(\d+)\s*[GgHhZz]',  # 频率、电压等
            r'(\d+)\s*[TBGMK]B?',  # 存储、内存大小
            r'(\d+)寸',  # 尺寸
            r'(\d+)路',  # 路数
            r'(\d+)\s*[MmBbPp]',  # 长度单位
            r'[A-Za-z0-9]+(?:[A-Z][a-z])+(?:[A-Z]{2,})?',  # 型号
            r'★?[A-D]\d+',  # 等级标记
        ]

        keywords = set()
        text_lower = text.lower()

        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            keywords.update(matches)

        # 添加特定关键词
        key_terms = ["linux", "windows", "hdmi", "usb", "type-c", "网口", "接口", "系统", "处理器", "芯片"]
        for term in key_terms:
            if term in text_lower:
                keywords.add(term)

        return keywords

    def _calculate_keyword_score(self, keywords1: set, keywords2: set) -> float:
        """计算关键词匹配得分"""
        if not keywords1 or not keywords2:
            return 50.0  # 默认分数

        intersection = len(keywords1 & keywords2)
        union = len(keywords1 | keywords2)

        if union == 0:
            return 50.0

        jaccard = intersection / union

        # 也考虑覆盖率
        coverage = intersection / len(keywords1) if keywords1 else 0

        return (jaccard * 0.4 + coverage * 0.6) * 100

    def _semantic_similarity(self, customer_req: CustomerRequirement, candidates: List[Product]) -> List[float]:
        """计算语义相似度"""
        customer_text = customer_req.tech_params
        customer_embedding = self.embedder.encode_single(customer_text)

        scores = []
        for candidate in candidates:
            candidate_embedding = self.embedder.encode_single(candidate.tech_params)

            # 余弦相似度
            similarity = np.dot(customer_embedding, candidate_embedding) / (
                np.linalg.norm(customer_embedding) * np.linalg.norm(candidate_embedding)
            )
            scores.append(similarity * 100)

        return scores

    def _get_best_candidate(self, keyword_scores: List[float], semantic_scores: List[float]) -> Optional[int]:
        """获取最佳候选索引"""
        if not keyword_scores or not semantic_scores:
            return None

        combined_scores = []
        for k, s in zip(keyword_scores, semantic_scores):
            combined = (
                k * self.keyword_weight +
                s * self.semantic_weight
            )
            combined_scores.append(combined)

        best_idx = np.argmax(combined_scores)
        return best_idx if combined_scores[best_idx] > 0 else None

    def _calculate_final_score(self, keyword_score: float, semantic_score: float, llm_score: float = None) -> float:
        """计算最终分数"""
        if llm_score is None:
            # 无 LLM 时，使用关键词和语义的加权平均
            total_weight = self.keyword_weight + self.semantic_weight
            if total_weight > 0:
                return (keyword_score * self.keyword_weight + semantic_score * self.semantic_weight) / total_weight
            return semantic_score

        return (
            keyword_score * self.keyword_weight +
            semantic_score * self.semantic_weight +
            llm_score * self.llm_weight
        )

    def _score_to_grade(self, score: float) -> str:
        """分数转等级"""
        if score >= config.MATCHING_THRESHOLD_HIGH:
            return "high"
        elif score >= config.MATCHING_THRESHOLD_LOW:
            return "medium"
        return "low"

    def _llm_judge(self, customer_req: CustomerRequirement, product: Product) -> Optional[Dict[str, Any]]:
        """调用 LLM 判读"""
        from backend.core.llm_judger import judge_match

        logger.info(f"LLM 判读: {self.llm_model_size} 模型")
        result = judge_match(
            customer_req.tech_params,
            product.tech_params,
            model_size=self.llm_model_size,
        )
        logger.info(f"LLM 判读结果: score={result.get('score')}")
        return result

    def _generate_match_basis(
        self,
        customer_req: CustomerRequirement,
        product: Product,
        keyword_score: float,
        semantic_score: float,
        llm_score: float = None,
        llm_reason: str = "",
    ) -> str:
        """生成匹配依据"""
        customer_keywords = self._extract_keywords(customer_req.tech_params)
        product_keywords = self._extract_keywords(product.tech_params)

        # 找到匹配的关键词
        matched = customer_keywords & product_keywords
        matched_str = "、".join(sorted(matched)) if matched else "关键参数"

        basis_parts = [
            f"关键词匹配得分: {keyword_score:.1f}%",
            f"语义相似度: {semantic_score:.1f}%",
            f"匹配的关键参数: {matched_str}",
        ]

        if llm_score is not None:
            basis_parts.append(f"LLM 判读得分: {llm_score:.1f}%")
            if llm_reason:
                basis_parts.append(f"LLM 判读理由: {llm_reason}")

        return "\n".join(basis_parts)


# 便捷函数
def create_matching_engine(
    keyword_weight: float = None,
    semantic_weight: float = None,
    llm_weight: float = None,
    threshold: float = None,
    llm_model_size: Literal["1.5B", "3B", "7B"] = None,
) -> MatchingEngine:
    return MatchingEngine(
        keyword_weight=keyword_weight,
        semantic_weight=semantic_weight,
        llm_weight=llm_weight,
        threshold=threshold,
        llm_model_size=llm_model_size,
    )
