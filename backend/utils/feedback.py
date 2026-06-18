"""
用户反馈与同义词库管理
"""
import json
from pathlib import Path
from typing import Dict, List, Set
from datetime import datetime

from backend.utils.logger import setup_logger

logger = setup_logger("feedback")

# 同义词词典文件
SYNONYM_FILE = Path("data/synonyms.json")
FEEDBACK_FILE = Path("data/feedback.json")


class SynonymManager:
    """同义词管理器"""

    def __init__(self):
        self._synonyms: Dict[str, List[str]] = {}
        self._load()

    def _load(self):
        """加载同义词"""
        if SYNONYM_FILE.exists():
            try:
                with open(SYNONYM_FILE, "r", encoding="utf-8") as f:
                    self._synonyms = json.load(f)
                logger.info(f"加载 {len(self._synonyms)} 个同义词组")
            except Exception as e:
                logger.error(f"加载同义词失败: {e}")

    def _save(self):
        """保存同义词"""
        try:
            SYNONYM_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(SYNONYM_FILE, "w", encoding="utf-8") as f:
                json.dump(self._synonyms, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存同义词失败: {e}")

    def add_synonym(self, term: str, synonyms: List[str]):
        """添加同义词"""
        self._synonyms[term] = synonyms
        self._save()
        logger.info(f"添加同义词: {term} -> {synonyms}")

    def get_synonyms(self, term: str) -> List[str]:
        """获取同义词"""
        return self._synonyms.get(term, [])

    def expand_term(self, term: str) -> Set[str]:
        """扩展术语，获取所有同义词"""
        expanded = {term}
        for key, synonyms in self._synonyms.items():
            if term.lower() in key.lower():
                expanded.add(key)
                expanded.update(synonyms)
            elif any(term.lower() in s.lower() for s in synonyms):
                expanded.add(key)
                expanded.update(synonyms)
        return expanded

    def expand_text(self, text: str) -> Set[str]:
        """扩展文本中的所有术语"""
        expanded = set()
        for term in text.split():
            expanded.update(self.expand_term(term))
        return expanded


class FeedbackManager:
    """用户反馈管理器"""

    def __init__(self):
        self._feedbacks: List[Dict] = []
        self._load()

    def _load(self):
        """加载反馈"""
        if FEEDBACK_FILE.exists():
            try:
                with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
                    self._feedbacks = json.load(f)
                logger.info(f"加载 {len(self._feedbacks)} 条反馈")
            except Exception as e:
                logger.error(f"加载反馈失败: {e}")

    def _save(self):
        """保存反馈"""
        try:
            FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
                json.dump(self._feedbacks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存反馈失败: {e}")

    def add_feedback(
        self,
        task_id: str,
        customer_product: str,
        matched_product: str,
        rating: int,
        correct: bool,
        comments: str = None,
    ):
        """添加反馈"""
        feedback = {
            "task_id": task_id,
            "customer_product": customer_product,
            "matched_product": matched_product,
            "rating": rating,
            "correct": correct,
            "comments": comments,
            "timestamp": datetime.now().isoformat(),
        }
        self._feedbacks.append(feedback)
        self._save()
        logger.info(f"添加反馈: {task_id} - 评分 {rating} - 正确: {correct}")

    def get_recent_feedbacks(self, limit: int = 100) -> List[Dict]:
        """获取最近的反馈"""
        return self._feedbacks[-limit:]

    def get_low_rating_count(self, threshold: int = 3) -> int:
        """获取低评分反馈数量"""
        return sum(1 for f in self._feedbacks if f["rating"] < threshold)

    def get_incorrect_count(self) -> int:
        """获取错误匹配数量"""
        return sum(1 for f in self._feedbacks if not f["correct"])


# 便捷函数
synonym_manager = SynonymManager()
feedback_manager = FeedbackManager()


def add_synonym(term: str, synonyms: List[str]):
    synonym_manager.add_synonym(term, synonyms)


def expand_term(term: str) -> Set[str]:
    return synonym_manager.expand_term(term)


def add_feedback(task_id: str, customer_product: str, matched_product: str, rating: int, correct: bool, comments: str = None):
    feedback_manager.add_feedback(task_id, customer_product, matched_product, rating, correct, comments)
