"""
批量匹配服务
"""
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from backend.models.batch_matching import (
    BatchMatchRequest,
    BatchMatchResponse,
    BatchMatchStatus,
    BatchMatchResult,
    BatchMatchResultItem,
    BatchMatchSummary,
    BatchMatchItem,
    ComparisonReport,
    ComparisonOverview,
    ComparisonInsight,
    ComparisonRecommendation,
)
from backend.core.matching_engine import MatchingEngine
from backend.models.matching import MatchingResult
from backend.models.customer_requirement import CustomerRequirement
from backend.utils.logger import setup_logger

logger = setup_logger("service.batch_matching")


class BatchMatchingService:
    """批量匹配服务（单例）"""

    _instance: Optional["BatchMatchingService"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._tasks: Dict[str, BatchMatchStatus] = {}
        self._results: Dict[str, List[BatchMatchResultItem]] = {}
        self._executor = ThreadPoolExecutor(max_workers=4)

    def create_batch_task(self, request: BatchMatchRequest) -> BatchMatchResponse:
        """创建批量匹配任务"""
        batch_id = f"BATCH_{datetime.now().strftime('%Y%m%d%H%M%S')}"

        status = BatchMatchStatus(
            batch_id=batch_id,
            status="pending",
            progress=0.0,
            completed=0,
            total=len(request.items),
        )
        self._tasks[batch_id] = status
        self._results[batch_id] = []

        # 异步执行
        asyncio.create_task(self._run_batch_matching(batch_id, request))

        return BatchMatchResponse(
            batch_id=batch_id,
            status="pending",
            total=len(request.items),
        )

    async def _run_batch_matching(self, batch_id: str, request: BatchMatchRequest):
        """执行批量匹配"""
        status = self._tasks.get(batch_id)
        if not status:
            return

        try:
            status.status = "running"
            status.started_at = datetime.now()

            engine = MatchingEngine(
                keyword_weight=request.keyword_weight,
                semantic_weight=request.semantic_weight,
                llm_weight=request.llm_weight,
                threshold=request.threshold,
                llm_model_size=request.llm_model,
            )

            results = []
            total = len(request.items)

            for i, item in enumerate(request.items):
                # 检查是否已取消
                current_status = self._tasks.get(batch_id)
                if current_status and current_status.status == "cancelled":
                    logger.info(f"批量任务已取消: {batch_id}")
                    return

                # 转换为 CustomerRequirement
                customer_req = CustomerRequirement(
                    name=item.customer_product_name,
                    tech_params=item.customer_tech_params,
                )

                # 执行匹配
                result_item = await asyncio.get_event_loop().run_in_executor(
                    self._executor,
                    engine.match,
                    customer_req,
                )

                if result_item:
                    results.append(BatchMatchResultItem(
                        customer_product_name=item.customer_product_name,
                        customer_tech_params=item.customer_tech_params,
                        matched_product_name=result_item.matched_product_name,
                        matched_model=result_item.matched_model,
                        matched_brand=result_item.matched_brand,
                        matched_tech_params=result_item.matched_tech_params,
                        match_score=result_item.match_score,
                        match_grade=result_item.match_grade,
                        match_basis=result_item.match_basis,
                        status="matched",
                    ))
                else:
                    results.append(BatchMatchResultItem(
                        customer_product_name=item.customer_product_name,
                        customer_tech_params=item.customer_tech_params,
                        status="no_match",
                    ))

                status.completed = i + 1
                status.progress = (i + 1) / total * 100
                self._results[batch_id] = results

            status.status = "completed"
            status.completed_at = datetime.now()
            status.progress = 100.0

            logger.info(f"批量匹配完成: {batch_id}, {len(results)}/{total} 匹配成功")

        except Exception as e:
            logger.error(f"批量匹配任务失败: {batch_id} - {e}")
            status.status = "failed"
            status.error = str(e)
            status.completed_at = datetime.now()

    def get_batch_status(self, batch_id: str) -> Optional[BatchMatchStatus]:
        """获取批量任务状态"""
        return self._tasks.get(batch_id)

    def get_batch_results(self, batch_id: str) -> Optional[BatchMatchResult]:
        """获取批量匹配结果"""
        status = self._tasks.get(batch_id)
        results = self._results.get(batch_id, [])

        if not status:
            return None

        # 计算摘要
        matched_count = sum(1 for r in results if r.status == "matched")
        unmatched_count = sum(1 for r in results if r.status == "no_match")
        failed_count = sum(1 for r in results if r.status == "failed")

        scores = [r.match_score for r in results if r.match_score is not None]
        avg_score = sum(scores) / len(scores) if scores else None

        high_count = sum(1 for r in results if r.match_grade == "high")
        medium_count = sum(1 for r in results if r.match_grade == "medium")
        low_count = sum(1 for r in results if r.match_grade == "low")

        summary = BatchMatchSummary(
            total_items=status.total,
            matched_count=matched_count,
            unmatched_count=unmatched_count,
            failed_count=failed_count,
            match_rate=(matched_count / status.total * 100) if status.total > 0 else 0,
            avg_score=avg_score,
            high_match_count=high_count,
            medium_match_count=medium_count,
            low_match_count=low_count,
        )

        return BatchMatchResult(
            batch_id=batch_id,
            results=results,
            summary=summary,
            created_at=status.started_at or datetime.now(),
        )

    def generate_comparison_report(self, batch_id: str) -> Optional[ComparisonReport]:
        """生成对比分析报告"""
        results = self.get_batch_results(batch_id)
        if not results:
            return None

        # 生成概览
        matched_results = [r for r in results.results if r.status == "matched"]
        unique_products = set(r.matched_product_name for r in matched_results if r.matched_product_name)

        quality_dist = {
            "high": results.summary.high_match_count,
            "medium": results.summary.medium_match_count,
            "low": results.summary.low_match_count,
            "no_match": results.summary.unmatched_count,
        }

        overview = ComparisonOverview(
            total_requirements=results.summary.total_items,
            total_products_matched=len(matched_results),
            unique_products_matched=len(unique_products),
            avg_match_score=results.summary.avg_score or 0,
            match_quality_distribution=quality_dist,
        )

        # 生成洞察
        insights = self._generate_insights(results.results)

        # 生成建议
        recommendations = self._generate_recommendations(results.results, insights)

        return ComparisonReport(
            batch_id=batch_id,
            overview=overview,
            insights=insights,
            recommendations=recommendations,
        )

    def _generate_insights(self, results: List[BatchMatchResultItem]) -> List[ComparisonInsight]:
        """生成洞察"""
        insights = []

        matched = [r for r in results if r.status == "matched"]
        unmatched = [r for r in results if r.status == "no_match"]

        # 匹配模式洞察
        if matched:
            scores_by_product = defaultdict(list)
            for r in matched:
                if r.matched_product_name:
                    scores_by_product[r.matched_product_name].append(r.match_score)

            # 找出最常被匹配的产品
            if scores_by_product:
                most_matched = max(scores_by_product.items(), key=lambda x: len(x[1]))
                avg_score = sum(scores_by_product[most_matched[0]]) / len(scores_by_product[most_matched[0]])
                insights.append(ComparisonInsight(
                    insight_type="pattern",
                    title="高频匹配产品",
                    description=f"'{most_matched[0]}' 被匹配 {len(most_matched[1])} 次，平均分 {avg_score:.1f}",
                    affected_items=[],
                ))

        # 未匹配洞察
        if unmatched:
            insights.append(ComparisonInsight(
                insight_type="gap",
                title="未匹配需求",
                description=f"有 {len(unmatched)} 个客户需求未能匹配到合适的产品",
                affected_items=[r.customer_product_name for r in unmatched[:5]],
            ))

        # 机会洞察
        low_score_matched = [r for r in matched if r.match_score and r.match_score < 60]
        if low_score_matched:
            insights.append(ComparisonInsight(
                insight_type="opportunity",
                title="提升机会",
                description=f"有 {len(low_score_matched)} 个匹配结果分数较低（<60），存在改进空间",
                affected_items=[r.customer_product_name for r in low_score_matched[:5]],
            ))

        return insights

    def _generate_recommendations(
        self,
        results: List[BatchMatchResultItem],
        insights: List[ComparisonInsight],
    ) -> List[ComparisonRecommendation]:
        """生成建议"""
        recommendations = []

        matched = [r for r in results if r.status == "matched"]

        # 基于洞察生成建议
        gap_insights = [i for i in insights if i.insight_type == "gap"]
        if gap_insights:
            recommendations.append(ComparisonRecommendation(
                recommendation_type="product",
                title="扩展产品线",
                description="针对未匹配的客户需求，建议评估是否需要扩展相关产品线",
                priority="high",
                expected_impact="提高匹配率",
            ))

        opportunity_insights = [i for i in insights if i.insight_type == "opportunity"]
        if opportunity_insights:
            recommendations.append(ComparisonRecommendation(
                recommendation_type="matching",
                title="优化匹配参数",
                description="部分匹配分数较低，建议调整匹配阈值或权重配置",
                priority="medium",
                expected_impact="提高匹配质量",
            ))

        # 基于匹配结果分布的建议
        high_count = sum(1 for r in matched if r.match_grade == "high")
        medium_count = sum(1 for r in matched if r.match_grade == "medium")

        if high_count > medium_count:
            recommendations.append(ComparisonRecommendation(
                recommendation_type="matching",
                title="保持当前策略",
                description="当前匹配策略效果良好，高质量匹配占比较高",
                priority="low",
                expected_impact="维持现状",
            ))

        return recommendations

    def cancel_batch_task(self, batch_id: str) -> bool:
        """取消批量任务"""
        status = self._tasks.get(batch_id)
        if not status:
            return False

        if status.status in ("completed", "failed", "cancelled"):
            return False

        status.status = "cancelled"
        return True


# 全局实例
_batch_matching_service: Optional[BatchMatchingService] = None


def get_batch_matching_service() -> BatchMatchingService:
    global _batch_matching_service
    if _batch_matching_service is None:
        _batch_matching_service = BatchMatchingService()
    return _batch_matching_service