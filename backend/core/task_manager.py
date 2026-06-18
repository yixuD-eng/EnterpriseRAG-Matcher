"""
异步任务管理器
用于管理长时间运行的任务状态
"""
import asyncio
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, Literal
from dataclasses import dataclass, field
from enum import Enum

from backend.utils.logger import setup_logger

logger = setup_logger("task_manager")


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"      # 等待中
    RUNNING = "running"      # 执行中
    COMPLETED = "completed"   # 已完成
    FAILED = "failed"        # 失败
    CANCELLED = "cancelled"  # 已取消


@dataclass
class Task:
    """任务对象"""
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    progress: float = 0.0
    total_chunks: int = 0
    completed_chunks: int = 0
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    # 额外的任务信息
    filepath: Optional[str] = None
    filename: Optional[str] = None
    parse_method: Optional[str] = None
    ai_model: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "progress": self.progress,
            "total_chunks": self.total_chunks,
            "completed_chunks": self.completed_chunks,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class TaskManager:
    """
    任务管理器
    管理异步任务的创建、状态查询、结果获取
    """

    def __init__(self):
        self._tasks: Dict[str, Task] = {}

    def create_task(self, total_chunks: int = 0) -> str:
        """
        创建新任务

        Args:
            total_chunks: 总块数（用于进度计算）

        Returns:
            task_id
        """
        task_id = f"TASK_{uuid.uuid4().hex[:12].upper()}"
        task = Task(
            task_id=task_id,
            total_chunks=total_chunks,
        )
        self._tasks[task_id] = task
        logger.info(f"创建任务: {task_id}")
        return task_id

    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        return self._tasks.get(task_id)

    def start_task(self, task_id: str):
        """标记任务开始执行"""
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now()
            logger.info(f"任务开始: {task_id}")

    def update_progress(self, task_id: str, completed_chunks: int = None, progress: float = None):
        """
        更新任务进度

        Args:
            task_id: 任务ID
            completed_chunks: 已完成的块数
            progress: 直接设置进度百分比
        """
        task = self._tasks.get(task_id)
        if not task:
            return

        if completed_chunks is not None:
            task.completed_chunks = completed_chunks
            if task.total_chunks > 0:
                task.progress = (completed_chunks / task.total_chunks) * 100
            else:
                task.progress = 0

        if progress is not None:
            task.progress = progress

    def complete_task(self, task_id: str, result: Any):
        """标记任务完成"""
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.completed_at = datetime.now()
            task.progress = 100.0
            logger.info(f"任务完成: {task_id}, 结果数: {len(result) if result else 0}")

    def fail_task(self, task_id: str, error: str):
        """标记任务失败"""
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.FAILED
            task.error = error
            task.completed_at = datetime.now()
            logger.error(f"任务失败: {task_id}, 错误: {error}")

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        task = self._tasks.get(task_id)
        if not task:
            return False
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            return False
        task.status = TaskStatus.CANCELLED
        task.completed_at = datetime.now()
        return True

    def is_running(self, task_id: str) -> bool:
        """检查任务是否在运行"""
        task = self._tasks.get(task_id)
        return task and task.status == TaskStatus.RUNNING

    def is_complete(self, task_id: str) -> bool:
        """检查任务是否完成"""
        task = self._tasks.get(task_id)
        return task and task.status == TaskStatus.COMPLETED

    def is_failed(self, task_id: str) -> bool:
        """检查任务是否失败"""
        task = self._tasks.get(task_id)
        return task and task.status == TaskStatus.FAILED

    def cleanup_old_tasks(self, max_age_hours: int = 24):
        """清理超过指定时间的旧任务"""
        now = datetime.now()
        to_delete = []
        for task_id, task in self._tasks.items():
            if task.completed_at:
                age = (now - task.completed_at).total_seconds() / 3600
                if age > max_age_hours:
                    to_delete.append(task_id)
        for task_id in to_delete:
            del self._tasks[task_id]
            logger.debug(f"清理旧任务: {task_id}")


# 全局任务管理器实例
task_manager = TaskManager()
