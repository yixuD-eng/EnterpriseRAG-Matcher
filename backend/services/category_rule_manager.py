"""
类别规则管理器
"""
import json
from pathlib import Path
from typing import Dict, List, Optional
import threading

from backend.models.category_rules import (
    CategoryRule,
    CategoryRuleCreate,
    CategoryRuleUpdate,
)
from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("service.category_rule_manager")

_category_rule_manager: Optional["CategoryRuleManager"] = None


class CategoryRuleManager:
    """类别规则管理器（单例）"""

    _instance: Optional["CategoryRuleManager"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._rules: Dict[str, CategoryRule] = {}
        self._rules_lock = threading.Lock()
        self._rules_file = config.DATA_DIR / "category_rules.json"
        self._load_rules()

    def _load_rules(self):
        """从文件加载规则"""
        if self._rules_file.exists():
            try:
                with open(self._rules_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for rule_data in data.get("rules", []):
                        rule = CategoryRule(**rule_data)
                        self._rules[rule.category] = rule
                logger.info(f"已加载 {len(self._rules)} 条类别规则")
            except Exception as e:
                logger.error(f"加载类别规则失败: {e}")

    def _save_rules(self):
        """保存规则到文件"""
        try:
            data = {
                "rules": [rule.model_dump() for rule in self._rules.values()]
            }
            with open(self._rules_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.debug(f"已保存 {len(self._rules)} 条类别规则")
        except Exception as e:
            logger.error(f"保存类别规则失败: {e}")

    def get_all_rules(self) -> List[CategoryRule]:
        """获取所有规则"""
        with self._rules_lock:
            return list(self._rules.values())

    def get_rule(self, category: str) -> Optional[CategoryRule]:
        """获取指定类别规则"""
        with self._rules_lock:
            return self._rules.get(category)

    def get_active_rule(self, category: str) -> Optional[CategoryRule]:
        """获取指定类别的激活规则"""
        rule = self.get_rule(category)
        if rule and rule.is_active:
            return rule
        return None

    def get_rule_for_product(self, product_category: str) -> Optional[CategoryRule]:
        """获取产品匹配的规则（支持模糊匹配）"""
        with self._rules_lock:
            # 精确匹配
            if product_category in self._rules:
                rule = self._rules[product_category]
                if rule.is_active:
                    return rule

            # 模糊匹配
            for category, rule in self._rules.items():
                if rule.is_active and (
                    category.lower() in product_category.lower() or
                    product_category.lower() in category.lower()
                ):
                    return rule

        return None

    def create_rule(self, request: CategoryRuleCreate) -> CategoryRule:
        """创建规则"""
        with self._rules_lock:
            if request.category in self._rules:
                raise ValueError(f"规则已存在: {request.category}")

            rule = CategoryRule(
                category=request.category,
                description=request.description,
                weights=request.weights,
                thresholds=request.thresholds,
                keyword_boost=request.keyword_boost or [],
                exclude_keywords=request.exclude_keywords or [],
                priority=request.priority or 0,
            )
            self._rules[request.category] = rule
            self._save_rules()
            logger.info(f"创建规则: {request.category}")
            return rule

    def update_rule(self, category: str, request: CategoryRuleUpdate) -> Optional[CategoryRule]:
        """更新规则"""
        with self._rules_lock:
            if category not in self._rules:
                return None

            rule = self._rules[category]

            if request.description is not None:
                rule.description = request.description
            if request.weights is not None:
                rule.weights = request.weights
            if request.thresholds is not None:
                rule.thresholds = request.thresholds
            if request.keyword_boost is not None:
                rule.keyword_boost = request.keyword_boost
            if request.exclude_keywords is not None:
                rule.exclude_keywords = request.exclude_keywords
            if request.is_active is not None:
                rule.is_active = request.is_active
            if request.priority is not None:
                rule.priority = request.priority

            rule.updated_at = datetime.now()
            self._save_rules()
            logger.info(f"更新规则: {category}")
            return rule

    def delete_rule(self, category: str) -> bool:
        """删除规则"""
        with self._rules_lock:
            if category in self._rules:
                del self._rules[category]
                self._save_rules()
                logger.info(f"删除规则: {category}")
                return True
            return False

    def activate_rule(self, category: str) -> Optional[CategoryRule]:
        """激活规则"""
        with self._rules_lock:
            if category not in self._rules:
                return None

            self._rules[category].is_active = True
            self._rules[category].updated_at = datetime.now()
            self._save_rules()
            logger.info(f"激活规则: {category}")
            return self._rules[category]

    def deactivate_rule(self, category: str) -> Optional[CategoryRule]:
        """停用规则"""
        with self._rules_lock:
            if category not in self._rules:
                return None

            self._rules[category].is_active = False
            self._rules[category].updated_at = datetime.now()
            self._save_rules()
            logger.info(f"停用规则: {category}")
            return self._rules[category]

    def get_rules_by_priority(self) -> List[CategoryRule]:
        """按优先级获取规则"""
        with self._rules_lock:
            return sorted(
                [r for r in self._rules.values() if r.is_active],
                key=lambda r: r.priority,
                reverse=True,
            )


def get_category_rule_manager() -> CategoryRuleManager:
    global _category_rule_manager
    if _category_rule_manager is None:
        _category_rule_manager = CategoryRuleManager()
    return _category_rule_manager