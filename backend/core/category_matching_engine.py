"""
类别匹配引擎
继承 MatchingEngine，支持按产品类别应用不同规则
"""
import re
from typing import List, Optional, Literal, Dict, Any

from backend.core.matching_engine import MatchingEngine
from backend.models.customer_requirement import CustomerRequirement
from backend.models.product import Product
from backend.models.matching import MatchingResult
from backend.models.category_rules import CategoryRule
from backend.services.category_rule_manager import get_category_rule_manager
from backend.utils.logger import setup_logger

logger = setup_logger("core.category_matching")

# 需要导入 datetime
from datetime import datetime


class CategoryMatchingEngine(MatchingEngine):
    """类别匹配引擎"""

    def __init__(
        self,
        keyword_weight: float = None,
        semantic_weight: float = None,
        llm_weight: float = None,
        threshold: float = None,
        llm_model_size: Literal["1.5B", "3B", "7B"] = None,
        category: Optional[str] = None,
    ):
        super().__init__(
            keyword_weight=keyword_weight,
            semantic_weight=semantic_weight,
            llm_weight=llm_weight,
            threshold=threshold,
            llm_model_size=llm_model_size,
        )

        # 加载类别规则
        self._category = category
        self._category_rule: Optional[CategoryRule] = None
        if category:
            self._load_category_rule(category)

    def _load_category_rule(self, category: str):
        """加载类别规则"""
        manager = get_category_rule_manager()
        rule = manager.get_rule_for_product(category)

        if rule:
            self._category_rule = rule
            # 应用类别特定配置
            self.keyword_weight = rule.weights.keyword_weight
            self.semantic_weight = rule.weights.semantic_weight
            self.llm_weight = rule.weights.llm_weight
            self.threshold = rule.thresholds.medium_threshold
            logger.info(f"应用类别规则: {category}, 阈值: {self.threshold}")

    def match(self, customer_req: CustomerRequirement, category: Optional[str] = None) -> Optional[MatchingResult]:
        """
        执行匹配（支持类别覆盖）

        Args:
            customer_req: 客户需求
            category: 可选的类别覆盖

        Returns:
            匹配结果
        """
        # 如果传入了新类别，加载对应规则
        if category and category != self._category:
            self._category = category
            self._load_category_rule(category)

        # 执行标准匹配流程
        return super().match(customer_req)

    def match_with_custom_rule(
        self,
        customer_req: CustomerRequirement,
        rule: CategoryRule,
    ) -> Optional[MatchingResult]:
        """使用指定规则进行匹配"""
        # 临时应用规则
        original_rule = self._category_rule
        original_keyword_weight = self.keyword_weight
        original_semantic_weight = self.semantic_weight
        original_llm_weight = self.llm_weight
        original_threshold = self.threshold

        self._category_rule = rule
        self.keyword_weight = rule.weights.keyword_weight
        self.semantic_weight = rule.weights.semantic_weight
        self.llm_weight = rule.weights.llm_weight
        self.threshold = rule.thresholds.medium_threshold

        try:
            return super().match(customer_req)
        finally:
            # 恢复原始配置
            self._category_rule = original_rule
            self.keyword_weight = original_keyword_weight
            self.semantic_weight = original_semantic_weight
            self.llm_weight = original_llm_weight
            self.threshold = original_threshold

    def _semantic_search(self, customer_req: CustomerRequirement, top_k: int = 20) -> List[Product]:
        """向量语义搜索（带类别关键词 boost）"""
        query_text = f"{customer_req.name}。{customer_req.tech_params}"

        # 如果有类别 boost 关键词，添加到查询
        if self._category_rule and self._category_rule.keyword_boost:
            boost_terms = " ".join(self._category_rule.keyword_boost)
            query_text = f"{query_text} {boost_terms}"

        query_embedding = self.embedder.encode_single(query_text)

        results = self.vector_store.search(
            query_embedding=query_embedding,
            n_results=top_k,
        )

        candidates = []
        if results["ids"] and results["ids"][0]:
            for i, prod_id in enumerate(results["ids"][0]):
                # 检查排除关键词
                if self._should_exclude_product(results["documents"][0][i]):
                    continue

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

    def _should_exclude_product(self, product_text: str) -> bool:
        """检查是否应该排除产品"""
        if not self._category_rule or not self._category_rule.exclude_keywords:
            return False

        text_lower = product_text.lower()
        for keyword in self._category_rule.exclude_keywords:
            if keyword.lower() in text_lower:
                logger.debug(f"产品因排除关键词 '{keyword}' 被排除")
                return True

        return False

    def _generate_match_basis(
        self,
        customer_req: CustomerRequirement,
        product: Product,
        keyword_score: float,
        semantic_score: float,
        llm_score: float = None,
        llm_reason: str = "",
    ) -> str:
        """生成匹配依据（包含类别规则信息）"""
        basis = super()._generate_match_basis(
            customer_req,
            product,
            keyword_score,
            semantic_score,
            llm_score,
            llm_reason,
        )

        # 添加类别规则信息
        if self._category_rule:
            basis = f"[类别: {self._category_rule.category}]\n{basis}"

        return basis


# 便捷函数
def create_category_matching_engine(
    keyword_weight: float = None,
    semantic_weight: float = None,
    llm_weight: float = None,
    threshold: float = None,
    llm_model_size: Literal["1.5B", "3B", "7B"] = None,
    category: Optional[str] = None,
) -> CategoryMatchingEngine:
    return CategoryMatchingEngine(
        keyword_weight=keyword_weight,
        semantic_weight=semantic_weight,
        llm_weight=llm_weight,
        threshold=threshold,
        llm_model_size=llm_model_size,
        category=category,
    )