"""
反馈服务
"""
import json
import hashlib
import re
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import threading

from backend.models.feedback import (
    Feedback,
    FeedbackCreate,
    FeedbackStats,
    FeedbackAnalysis,
    FeedbackExport,
    ExtractionFeedback,
    ExtractionFeedbackCreate,
    ExtractionFeedbackResponse,
    ExtractionRule,
)
from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("service.feedback")

_feedback_service: Optional["FeedbackService"] = None


class FeedbackService:
    """反馈服务（单例）"""

    _instance: Optional["FeedbackService"] = None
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
        self._feedbacks: List[Feedback] = []
        self._extraction_feedbacks: List[ExtractionFeedback] = []
        self._extraction_rules: List[ExtractionRule] = []
        self._feedbacks_lock = threading.Lock()
        self._feedbacks_file = config.DATA_DIR / "feedbacks.json"
        self._extraction_feedbacks_file = config.DATA_DIR / "extraction_feedbacks.json"
        self._extraction_rules_file = config.DATA_DIR / "extraction_rules.json"
        self._load_feedbacks()
        self._load_extraction_data()

    def _load_feedbacks(self):
        """从文件加载反馈"""
        if self._feedbacks_file.exists():
            try:
                with open(self._feedbacks_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for fb_data in data.get("feedbacks", []):
                        # 转换 submitted_at 字符串回 datetime
                        if isinstance(fb_data.get("submitted_at"), str):
                            fb_data["submitted_at"] = datetime.fromisoformat(fb_data["submitted_at"])
                        feedback = Feedback(**fb_data)
                        self._feedbacks.append(feedback)
                logger.info(f"已加载 {len(self._feedbacks)} 条反馈记录")
            except Exception as e:
                logger.error(f"加载反馈记录失败: {e}")

    def _save_feedbacks(self):
        """保存反馈到文件"""
        try:
            data = {
                "feedbacks": [fb.model_dump() for fb in self._feedbacks],
                "last_updated": datetime.now().isoformat(),
            }
            with open(self._feedbacks_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.debug(f"已保存 {len(self._feedbacks)} 条反馈记录")
        except Exception as e:
            logger.error(f"保存反馈记录失败: {e}")

    def submit_feedback(self, request: FeedbackCreate) -> Feedback:
        """提交反馈"""
        with self._feedbacks_lock:
            feedback = Feedback(
                task_id=request.task_id,
                customer_product_name=request.customer_product_name,
                matched_product_name=request.matched_product_name,
                match_score=request.match_score,
                verdict=request.verdict,
                comment=request.comment,
                rating=request.rating,
                metadata=request.metadata or {},
            )
            self._feedbacks.append(feedback)
            self._save_feedbacks()
            logger.info(f"收到反馈: {feedback.feedback_id}, verdict: {feedback.verdict}")
            return feedback

    def get_feedback(self, feedback_id: str) -> Optional[Feedback]:
        """获取反馈"""
        with self._feedbacks_lock:
            for fb in self._feedbacks:
                if fb.feedback_id == feedback_id:
                    return fb
            return None

    def get_all_feedbacks(self, limit: int = 100) -> List[Feedback]:
        """获取所有反馈"""
        with self._feedbacks_lock:
            return sorted(self._feedbacks, key=lambda f: f.submitted_at, reverse=True)[:limit]

    def get_feedbacks_by_task(self, task_id: str) -> List[Feedback]:
        """获取指定任务的反馈"""
        with self._feedbacks_lock:
            return [fb for fb in self._feedbacks if fb.task_id == task_id]

    def get_stats(self, since: Optional[datetime] = None) -> FeedbackStats:
        """获取反馈统计"""
        with self._feedbacks_lock:
            feedbacks = self._feedbacks
            if since:
                feedbacks = [fb for fb in feedbacks if fb.submitted_at >= since]

            total = len(feedbacks)
            if total == 0:
                return FeedbackStats(
                    total_feedbacks=0,
                    correct_count=0,
                    incorrect_count=0,
                    partial_count=0,
                    accuracy=0.0,
                    avg_rating=None,
                    rating_distribution={},
                    recent_trend=[],
                )

            correct = sum(1 for fb in feedbacks if fb.verdict == "correct")
            incorrect = sum(1 for fb in feedbacks if fb.verdict == "incorrect")
            partial = sum(1 for fb in feedbacks if fb.verdict == "partial")

            # 计算准确率 (correct + partial * 0.5) / total
            accuracy = (correct + partial * 0.5) / total * 100

            # 评分统计
            ratings = [fb.rating for fb in feedbacks if fb.rating is not None]
            avg_rating = sum(ratings) / len(ratings) if ratings else None

            rating_dist = defaultdict(int)
            for r in ratings:
                rating_dist[r] += 1

            # 最近趋势（按天）
            recent_trend = self._calculate_trend(feedbacks)

            return FeedbackStats(
                total_feedbacks=total,
                correct_count=correct,
                incorrect_count=incorrect,
                partial_count=partial,
                accuracy=accuracy,
                avg_rating=avg_rating,
                rating_distribution=dict(rating_dist),
                recent_trend=recent_trend,
            )

    def _calculate_trend(self, feedbacks: List[Feedback], days: int = 7) -> List[dict]:
        """计算最近趋势"""
        trend = []
        now = datetime.now()

        for i in range(days):
            day_start = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
            day_end = day_start + timedelta(days=1)

            day_feedbacks = [
                fb for fb in feedbacks
                if day_start <= fb.submitted_at < day_end
            ]

            day_correct = sum(1 for fb in day_feedbacks if fb.verdict == "correct")
            day_total = len(day_feedbacks)
            day_accuracy = (day_correct / day_total * 100) if day_total > 0 else None

            trend.append({
                "date": day_start.strftime("%Y-%m-%d"),
                "count": day_total,
                "accuracy": day_accuracy,
            })

        return list(reversed(trend))

    def get_analysis(self) -> FeedbackAnalysis:
        """获取反馈分析"""
        with self._feedbacks_lock:
            feedbacks = self._feedbacks

            total = len(feedbacks)
            if total == 0:
                return FeedbackAnalysis(
                    overall_accuracy=0.0,
                    accuracy_by_grade={},
                    common_mismatch_patterns=[],
                    improvement_suggestions=["暂无反馈数据"],
                    data_quality={"status": "no_data"},
                )

            # 整体准确率
            correct = sum(1 for fb in feedbacks if fb.verdict == "correct")
            partial = sum(1 for fb in feedbacks if fb.verdict == "partial")
            overall_accuracy = (correct + partial * 0.5) / total * 100

            # 按匹配等级准确率
            grade_stats = defaultdict(lambda: {"correct": 0, "total": 0})
            for fb in feedbacks:
                grade = self._score_to_grade(fb.match_score)
                grade_stats[grade]["total"] += 1
                if fb.verdict == "correct":
                    grade_stats[grade]["correct"] += 1

            accuracy_by_grade = {}
            for grade, stats in grade_stats.items():
                if stats["total"] > 0:
                    accuracy_by_grade[grade] = stats["correct"] / stats["total"] * 100

            # 常见错误模式
            mismatch_patterns = self._find_mismatch_patterns(feedbacks)

            # 改进建议
            suggestions = self._generate_suggestions(feedbacks, accuracy_by_grade, mismatch_patterns)

            # 数据质量
            data_quality = {
                "total_records": total,
                "has_ratings": sum(1 for fb in feedbacks if fb.rating is not None),
                "has_comments": sum(1 for fb in feedbacks if fb.comment),
                "coverage": f"{total} 条记录",
            }

            return FeedbackAnalysis(
                overall_accuracy=overall_accuracy,
                accuracy_by_grade=accuracy_by_grade,
                common_mismatch_patterns=mismatch_patterns,
                improvement_suggestions=suggestions,
                data_quality=data_quality,
            )

    def _score_to_grade(self, score: float) -> str:
        """分数转等级"""
        if score >= 70:
            return "high"
        elif score >= 40:
            return "medium"
        return "low"

    def _find_mismatch_patterns(self, feedbacks: List[Feedback]) -> List[str]:
        """找出常见的错误匹配模式"""
        patterns = []

        incorrect = [fb for fb in feedbacks if fb.verdict == "incorrect"]
        partial = [fb for fb in feedbacks if fb.verdict == "partial"]

        # 分析低分但正确的情况
        low_score_correct = [
            fb for fb in feedbacks
            if fb.verdict == "correct" and fb.match_score < 50
        ]
        if len(low_score_correct) > 3:
            patterns.append(f"有 {len(low_score_correct)} 个低分(<50)但正确的匹配，可能阈值设置过低")

        # 分析高分但错误的情况
        high_score_incorrect = [
            fb for fb in feedbacks
            if fb.verdict == "incorrect" and fb.match_score >= 60
        ]
        if len(high_score_incorrect) > 3:
            patterns.append(f"有 {len(high_score_incorrect)} 个高分(>=60)但错误的匹配，可能需要调整权重")

        # 分析 partial 的原因
        if len(partial) > len(incorrect):
            patterns.append(f"部分正确(partial)比例较高，可能存在参数模糊或匹配逻辑问题")

        return patterns

    def _generate_suggestions(
        self,
        feedbacks: List[Feedback],
        accuracy_by_grade: dict,
        patterns: List[str],
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []

        # 基于准确率的分析
        if "low" in accuracy_by_grade and accuracy_by_grade["low"] < 50:
            suggestions.append("低匹配分数的结果准确率较低，建议优化低分区间的匹配逻辑")

        if "high" in accuracy_by_grade and accuracy_by_grade["high"] < 70:
            suggestions.append("高匹配分数的结果准确率未达到预期，可能需要调整 LLM 判读权重")

        # 基于错误模式
        if len(patterns) > 0:
            suggestions.append(f"发现 {len(patterns)} 种常见错误模式，建议分析具体原因")

        # 基于评分
        ratings = [fb.rating for fb in feedbacks if fb.rating is not None]
        if ratings:
            avg_rating = sum(ratings) / len(ratings)
            if avg_rating < 3.5:
                suggestions.append(f"用户平均评分较低({avg_rating:.1f}/5)，建议提升匹配质量")

        if not suggestions:
            suggestions.append("当前匹配效果良好，继续保持")

        return suggestions

    def export_training_data(self, format: str = "json") -> FeedbackExport:
        """导出训练数据"""
        with self._feedbacks_lock:
            records = []
            for fb in self._feedbacks:
                records.append({
                    "customer_product_name": fb.customer_product_name,
                    "matched_product_name": fb.matched_product_name,
                    "match_score": fb.match_score,
                    "verdict": fb.verdict,
                    "comment": fb.comment,
                    "rating": fb.rating,
                    "submitted_at": fb.submitted_at.isoformat(),
                })

            return FeedbackExport(
                exported_at=datetime.now(),
                total_records=len(records),
                records=records,
                format=format,
            )

    def clear_old_feedbacks(self, days: int = 90):
        """清除旧反馈"""
        with self._feedbacks_lock:
            cutoff = datetime.now() - timedelta(days=days)
            original_count = len(self._feedbacks)
            self._feedbacks = [fb for fb in self._feedbacks if fb.submitted_at >= cutoff]
            removed = original_count - len(self._feedbacks)

            if removed > 0:
                self._save_feedbacks()
                logger.info(f"已清除 {removed} 条旧反馈记录")

            return removed

    # ==================== P2-2: 抽取反馈与学习闭环 ====================

    def _load_extraction_data(self):
        """加载抽取反馈和规则"""
        # 加载抽取反馈
        if self._extraction_feedbacks_file.exists():
            try:
                with open(self._extraction_feedbacks_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for ef_data in data.get("feedbacks", []):
                        if isinstance(ef_data.get("submitted_at"), str):
                            ef_data["submitted_at"] = datetime.fromisoformat(ef_data["submitted_at"])
                        self._extraction_feedbacks.append(ExtractionFeedback(**ef_data))
                logger.info(f"已加载 {len(self._extraction_feedbacks)} 条抽取反馈")
            except Exception as e:
                logger.error(f"加载抽取反馈失败: {e}")

        # 加载学习到的规则
        if self._extraction_rules_file.exists():
            try:
                with open(self._extraction_rules_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for rule_data in data.get("rules", []):
                        if isinstance(rule_data.get("last_updated"), str):
                            rule_data["last_updated"] = datetime.fromisoformat(rule_data["last_updated"])
                        self._extraction_rules.append(ExtractionRule(**rule_data))
                logger.info(f"已加载 {len(self._extraction_rules)} 条学习规则")
            except Exception as e:
                logger.error(f"加载学习规则失败: {e}")

    def _save_extraction_data(self):
        """保存抽取反馈和规则"""
        try:
            with open(self._extraction_feedbacks_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "feedbacks": [ef.model_dump(mode="json") for ef in self._extraction_feedbacks],
                        "last_updated": datetime.now().isoformat(),
                    },
                    f, ensure_ascii=False, indent=2,
                )
            with open(self._extraction_rules_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "rules": [r.model_dump(mode="json") for r in self._extraction_rules],
                        "last_updated": datetime.now().isoformat(),
                    },
                    f, ensure_ascii=False, indent=2,
                )
        except Exception as e:
            logger.error(f"保存抽取数据失败: {e}")

    def submit_extraction_feedback(
        self, request: ExtractionFeedbackCreate,
    ) -> ExtractionFeedbackResponse:
        """提交抽取反馈

        每次提交：
        1. 记录反馈（extracted_text vs correct_text）
        2. diff 分析（缺失字段、新增字段）
        3. 当某 (parse_method, filename_pattern) 的错误反馈 ≥3 次时，自动生成规则
        """
        with self._feedbacks_lock:
            feedback = ExtractionFeedback(
                task_id=request.task_id,
                parse_method=request.parse_method,
                source_filename=request.source_filename,
                product_name=request.product_name,
                extracted_text=request.extracted_text,
                correct_text=request.correct_text,
                is_correct=request.is_correct,
                is_complete=request.is_complete,
                missing_fields=request.missing_fields or [],
            )
            self._extraction_feedbacks.append(feedback)

            # 学习新模式
            learned_patterns = []
            if not request.is_correct or not request.is_complete:
                learned_patterns = self._learn_from_feedback(feedback)

            self._save_extraction_data()
            logger.info(
                f"收到抽取反馈: {feedback.feedback_id}, "
                f"correct={request.is_correct}, complete={request.is_complete}"
            )

            return ExtractionFeedbackResponse(
                success=True,
                feedback=feedback,
                learned_patterns=learned_patterns,
                message="反馈已记录" + (f",学习到 {len(learned_patterns)} 条规则" if learned_patterns else ""),
            )

    def _learn_from_feedback(self, feedback: ExtractionFeedback) -> List[str]:
        """P2-2: 从单条反馈中学习模式

        策略：
        1. 计算 filename 的结构指纹（前缀 + 扩展名前缀）
        2. 找到所有相同 (parse_method, filename_pattern) 的负面反馈
        3. 累积达到 3 次 → 自动生成 ExtractionRule
        """
        learned = []

        # 计算 filename 模板（如 "招标_2024_001_*.xlsx" → "招标_2024_*"）
        filename_template = self._extract_filename_template(feedback.source_filename)
        pattern_signature = self._compute_pattern_signature(
            filename_template, feedback.parse_method
        )

        # 找相同模式的所有负面反馈
        same_pattern_negatives = [
            ef for ef in self._extraction_feedbacks
            if ef.parse_method == feedback.parse_method
            and self._extract_filename_template(ef.source_filename) == filename_template
            and (not ef.is_correct or not ef.is_complete)
            and ef.feedback_id != feedback.feedback_id
        ]

        # 已存在规则则累加；否则新建
        existing_rule = next(
            (r for r in self._extraction_rules
             if r.pattern_signature == pattern_signature),
            None
        )

        if existing_rule:
            existing_rule.feedback_count = len(same_pattern_negatives) + 1
            existing_rule.last_updated = datetime.now()
            learned.append(
                f"已更新规则 {existing_rule.rule_id}: {filename_template} 偏好 {existing_rule.prefer_method}"
            )
        elif len(same_pattern_negatives) >= 2:  # 当前 + 2 = 3 次触发
            # 选择不同的解析方法
            prefer_method = self._suggest_better_method(feedback.parse_method)
            new_rule = ExtractionRule(
                pattern_signature=pattern_signature,
                source_template=filename_template,
                prefer_method=prefer_method,
                confidence_boost=0.15,
                feedback_count=len(same_pattern_negatives) + 1,
                notes=f"自动生成: {feedback.parse_method} 失败 {len(same_pattern_negatives) + 1} 次",
            )
            self._extraction_rules.append(new_rule)
            learned.append(
                f"生成新规则 {new_rule.rule_id}: {filename_template} → prefer_method={prefer_method}"
            )

        return learned

    def _extract_filename_template(self, filename: str) -> str:
        """提取文件名模板（替换数字部分为 *）"""
        # 替换连续数字为 *
        template = re.sub(r'\d+', '*', filename)
        # 替换日期为 *
        template = re.sub(r'\d{4}[-_]\d{1,2}[-_]\d{1,2}', '*', template)
        return template

    def _compute_pattern_signature(self, filename_template: str, parse_method: str) -> str:
        """计算 pattern signature（用于规则去重）"""
        key = f"{parse_method}|{filename_template}"
        return hashlib.md5(key.encode("utf-8")).hexdigest()[:16]

    def _suggest_better_method(self, current_method: str) -> str:
        """基于历史数据推荐更好的解析方法"""
        # 统计所有方法在该 filename template 下的失败率
        method_failure_rate = {}
        for ef in self._extraction_feedbacks:
            tpl = self._extract_filename_template(ef.source_filename)
            if tpl == self._extract_filename_template(ef.parse_method):
                continue
            if (not ef.is_correct or not ef.is_complete):
                method_failure_rate[ef.parse_method] = method_failure_rate.get(ef.parse_method, 0) + 1

        # 选择失败率最低的方法
        candidates = ["text", "ai", "smart"]
        best = next((m for m in candidates if m != current_method and method_failure_rate.get(m, 0) < 2), "text")
        return best

    def get_recommended_method(self, filename: str) -> Tuple[str, float]:
        """P2-2: 获取推荐解析方法（基于学习规则）

        Returns:
            (method, confidence_boost)
        """
        template = self._extract_filename_template(filename)

        for rule in self._extraction_rules:
            if rule.source_template and rule.source_template == template:
                logger.info(
                    f"  [learned-rule] 文件 {filename} 匹配规则 {rule.rule_id}: "
                    f"prefer={rule.prefer_method}, boost={rule.confidence_boost}"
                )
                return rule.prefer_method, rule.confidence_boost

        return "text", 0.0  # 默认

    def record_extraction_metadata(
        self,
        task_id: str,
        parse_method: str,
        filename: str,
        products: List[Dict],
    ) -> None:
        """P2-2: 记录抽取元数据（用于后续反馈对照）

        在 upload_service 抽取完成后调用，保存 (产品, 字段, 来源路径, 抽取内容) 元数据
        """
        with self._feedbacks_lock:
            # 在 metadata 中记录每条产品的抽取结果（用于反馈时比对）
            for p in products:
                p_meta = {
                    "task_id": task_id,
                    "parse_method": parse_method,
                    "filename": filename,
                    "product_name": p.get("name", ""),
                    "extracted_text": p.get("tech_params", ""),
                    "confidence": p.get("confidence"),
                    "section": p.get("section"),
                    "extracted_at": datetime.now().isoformat(),
                }
                # 写入单独的元数据文件（便于反馈时查询）
                metadata_file = config.DATA_DIR / f"extraction_meta_{task_id}.json"
                try:
                    if metadata_file.exists():
                        with open(metadata_file, "r", encoding="utf-8") as f:
                            existing = json.load(f)
                    else:
                        existing = {"task_id": task_id, "products": []}
                    existing["products"].append(p_meta)
                    with open(metadata_file, "w", encoding="utf-8") as f:
                        json.dump(existing, f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.warning(f"  [extraction-meta] 写入元数据失败: {e}")


def get_feedback_service() -> FeedbackService:
    global _feedback_service
    if _feedback_service is None:
        _feedback_service = FeedbackService()
    return _feedback_service