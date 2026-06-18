"""
指标收集器（单例）
记录 API/任务指标
"""
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
import threading
import json
from pathlib import Path

from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("monitoring.metrics")


@dataclass
class ApiCallRecord:
    """API 调用记录"""
    endpoint: str
    method: str
    status_code: int
    duration_ms: float
    timestamp: datetime = field(default_factory=datetime.now)
    error: Optional[str] = None


@dataclass
class TaskRecord:
    """任务执行记录"""
    task_id: str
    task_type: str
    status: str
    duration_ms: Optional[float] = None
    timestamp: datetime = field(default_factory=datetime.now)
    error: Optional[str] = None


class MetricsCollector:
    """指标收集器（线程安全单例）"""

    _instance: Optional["MetricsCollector"] = None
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

        self._api_calls: List[ApiCallRecord] = []
        self._task_records: List[TaskRecord] = []
        self._api_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "count": 0,
            "total_duration": 0,
            "errors": 0,
            "durations": [],
        })
        self._task_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "count": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
            "total_duration": 0,
            "durations": [],
        })
        self._data_lock = threading.Lock()
        self._max_records = 10000
        self._max_duration_history = 1000

    def record_api_call(
        self,
        endpoint: str,
        method: str,
        status_code: int,
        duration_ms: float,
        error: Optional[str] = None,
    ):
        """记录 API 调用"""
        with self._data_lock:
            record = ApiCallRecord(
                endpoint=endpoint,
                method=method,
                status_code=status_code,
                duration_ms=duration_ms,
                error=error,
            )
            self._api_calls.append(record)

            # 更新统计
            key = f"{method} {endpoint}"
            self._api_stats[key]["count"] += 1
            self._api_stats[key]["total_duration"] += duration_ms
            if status_code >= 400 or error:
                self._api_stats[key]["errors"] += 1
            self._api_stats[key]["durations"].append(duration_ms)
            if len(self._api_stats[key]["durations"]) > self._max_duration_history:
                self._api_stats[key]["durations"] = self._api_stats[key]["durations"][-self._max_duration_history:]

            # 限制记录数量
            if len(self._api_calls) > self._max_records:
                self._api_calls = self._api_calls[-self._max_records // 2:]

    def record_task(
        self,
        task_id: str,
        task_type: str,
        status: str,
        duration_ms: Optional[float] = None,
        error: Optional[str] = None,
    ):
        """记录任务执行"""
        with self._data_lock:
            record = TaskRecord(
                task_id=task_id,
                task_type=task_type,
                status=status,
                duration_ms=duration_ms,
                error=error,
            )
            self._task_records.append(record)

            # 更新统计
            self._task_stats[task_type]["count"] += 1
            if status == "completed":
                self._task_stats[task_type]["completed"] += 1
                if duration_ms is not None:
                    self._task_stats[task_type]["total_duration"] += duration_ms
                    self._task_stats[task_type]["durations"].append(duration_ms)
                    if len(self._task_stats[task_type]["durations"]) > self._max_duration_history:
                        self._task_stats[task_type]["durations"] = self._task_stats[task_type]["durations"][-self._max_duration_history:]
            elif status == "failed":
                self._task_stats[task_type]["failed"] += 1
            elif status == "cancelled":
                self._task_stats[task_type]["cancelled"] += 1

            # 限制记录数量
            if len(self._task_records) > self._max_records:
                self._task_records = self._task_records[-self._max_records // 2:]

    def get_api_stats(self, since: Optional[datetime] = None) -> Dict[str, Any]:
        """获取 API 统计信息"""
        with self._data_lock:
            # 过滤时间范围内的调用
            calls = self._api_calls
            if since:
                calls = [c for c in calls if c.timestamp >= since]

            # 计算总体统计
            total_calls = len(calls)
            total_errors = sum(1 for c in calls if c.status_code >= 400 or c.error)
            total_duration = sum(c.duration_ms for c in calls)

            # 收集所有持续时间用于百分位数计算
            all_durations = sorted([c.duration_ms for c in calls])

            # 计算百分位数
            def percentile(data: List[float], p: float) -> float:
                if not data:
                    return 0.0
                idx = int(len(data) * p / 100)
                idx = min(idx, len(data) - 1)
                return data[idx]

            return {
                "total_calls": total_calls,
                "total_errors": total_errors,
                "error_rate": (total_errors / total_calls * 100) if total_calls > 0 else 0,
                "avg_duration_ms": (total_duration / total_calls) if total_calls > 0 else 0,
                "p50_ms": percentile(all_durations, 50),
                "p95_ms": percentile(all_durations, 95),
                "p99_ms": percentile(all_durations, 99),
                "endpoints": dict(self._api_stats),
                "recent_calls": [
                    {
                        "endpoint": c.endpoint,
                        "method": c.method,
                        "status_code": c.status_code,
                        "duration_ms": c.duration_ms,
                        "timestamp": c.timestamp.isoformat(),
                        "error": c.error,
                    }
                    for c in calls[-100:]
                ],
            }

    def get_task_stats(self, since: Optional[datetime] = None) -> Dict[str, Any]:
        """获取任务统计信息"""
        with self._data_lock:
            records = self._task_records
            if since:
                records = [r for r in records if r.timestamp >= since]

            total_tasks = len(records)
            completed = sum(1 for r in records if r.status == "completed")
            failed = sum(1 for r in records if r.status == "failed")
            cancelled = sum(1 for r in records if r.status == "cancelled")

            # 计算平均执行时间
            completed_records = [r for r in records if r.status == "completed" and r.duration_ms is not None]
            avg_duration = sum(r.duration_ms for r in completed_records) / len(completed_records) if completed_records else 0

            return {
                "total_tasks": total_tasks,
                "completed": completed,
                "failed": failed,
                "cancelled": cancelled,
                "success_rate": (completed / total_tasks * 100) if total_tasks > 0 else 0,
                "avg_duration_ms": avg_duration,
                "task_types": dict(self._task_stats),
                "recent_tasks": [
                    {
                        "task_id": r.task_id,
                        "task_type": r.task_type,
                        "status": r.status,
                        "duration_ms": r.duration_ms,
                        "timestamp": r.timestamp.isoformat(),
                        "error": r.error,
                    }
                    for r in records[-100:]
                ],
            }

    def get_all_stats(self) -> Dict[str, Any]:
        """获取所有统计信息"""
        return {
            "api": self.get_api_stats(),
            "tasks": self.get_task_stats(),
            "generated_at": datetime.now().isoformat(),
        }

    def get_api_history(
        self,
        endpoint: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        """获取 API 调用历史"""
        with self._data_lock:
            records = self._api_calls
            if since:
                records = [r for r in records if r.timestamp >= since]
            if endpoint:
                records = [r for r in records if r.endpoint == endpoint]
            records = records[-limit:]

            return [
                {
                    "endpoint": r.endpoint,
                    "method": r.method,
                    "status_code": r.status_code,
                    "duration_ms": r.duration_ms,
                    "timestamp": r.timestamp.isoformat(),
                    "error": r.error,
                }
                for r in records
            ]

    def clear_old_records(self, hours: int = 24):
        """清除旧记录"""
        with self._data_lock:
            cutoff = datetime.now() - timedelta(hours=hours)
            self._api_calls = [c for c in self._api_calls if c.timestamp >= cutoff]
            self._task_records = [r for r in self._task_records if r.timestamp >= cutoff]


# 全局实例获取函数
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector