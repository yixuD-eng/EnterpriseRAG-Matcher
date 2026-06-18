"""
匹配服务
"""
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any
from concurrent.futures import ThreadPoolExecutor

from backend.models.matching import (
    MatchingRequest,
    MatchingResponse,
    MatchingStatus,
    MatchingResult,
)
from backend.core.matching_engine import MatchingEngine
from backend.services.report_service import ReportService
from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("service.matching")


class MatchingService:
    """匹配服务"""

    def __init__(self):
        self._tasks: Dict[str, MatchingStatus] = {}
        self._results: Dict[str, List[MatchingResult]] = {}
        self._reports: Dict[str, str] = {}  # task_id -> report_path
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._report_service = ReportService(output_dir=str(config.DATA_DIR / "reports"))

    def create_task(self, request: MatchingRequest) -> MatchingResponse:
        """创建匹配任务"""
        task_id = f"TASK_{datetime.now().strftime('%Y%m%d%H%M%S')}"

        status = MatchingStatus(
            task_id=task_id,
            status="pending",
            progress=0.0,
            completed=0,
            total=len(request.customer_requirements),
        )
        self._tasks[task_id] = status
        self._results[task_id] = []

        # 异步执行匹配
        asyncio.create_task(self._run_matching(task_id, request))

        return MatchingResponse(
            task_id=task_id,
            status="pending",
            total=len(request.customer_requirements),
        )

    async def _run_matching(self, task_id: str, request: MatchingRequest):
        """执行匹配任务"""
        status = self._tasks.get(task_id)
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
            total = len(request.customer_requirements)

            for i, req in enumerate(request.customer_requirements):
                # 检查是否已取消
                if self._tasks.get(task_id, MatchingStatus(task_id="", status="pending", progress=0, completed=0, total=0)).status == "cancelled":
                    logger.info(f"任务已取消: {task_id}")
                    return

                result = await asyncio.get_event_loop().run_in_executor(
                    self._executor,
                    engine.match,
                    req,
                )

                if result:
                    results.append(result)

                status.completed = i + 1
                status.progress = (i + 1) / total * 100
                self._results[task_id] = results

            status.status = "completed"
            status.completed_at = datetime.now()
            status.progress = 100.0

            # 生成Excel报告
            if results:
                try:
                    report_filename = f"matching_{task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                    report_path = self._report_service.generate_excel_report(
                        results=results,
                        filename=report_filename,
                    )
                    self._reports[task_id] = report_path
                    logger.info(f"匹配报告已生成: {report_path}")
                except Exception as e:
                    logger.warning(f"生成匹配报告失败: {e}")

            logger.info(f"匹配完成: {task_id}, {len(results)}/{total} 匹配成功")

        except Exception as e:
            logger.error(f"匹配任务失败: {task_id} - {e}")
            status.status = "failed"
            status.error = str(e)
            status.completed_at = datetime.now()

    def get_status(self, task_id: str) -> Optional[MatchingStatus]:
        """获取任务状态"""
        return self._tasks.get(task_id)

    def get_results(self, task_id: str, min_score: float = None) -> List[MatchingResult]:
        """获取匹配结果"""
        results = self._results.get(task_id, [])

        if min_score is not None:
            results = [r for r in results if r.match_score >= min_score]

        return results

    def get_report_path(self, task_id: str) -> Optional[str]:
        """获取匹配报告路径"""
        return self._reports.get(task_id)

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        status = self._tasks.get(task_id)
        if not status:
            return False

        if status.status in ("completed", "failed", "cancelled"):
            return False

        status.status = "cancelled"
        return True
