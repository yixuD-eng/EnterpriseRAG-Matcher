"""
性能监控装饰器
"""
import time
import functools
from typing import Callable, Optional, Any
import threading

from backend.monitoring.metrics_collector import get_metrics_collector
from backend.utils.logger import setup_logger

logger = setup_logger("monitoring.performance")

_performance_monitor: Optional["PerformanceMonitor"] = None


class PerformanceMonitor:
    """性能监控器"""

    def __init__(self):
        self._collector = get_metrics_collector()
        self._active_tasks: dict[str, float] = {}
        self._task_lock = threading.Lock()

    def start_task(self, task_id: str, task_type: str):
        """标记任务开始"""
        with self._task_lock:
            self._active_tasks[task_id] = time.time()
        logger.debug(f"任务开始: {task_id} ({task_type})")

    def end_task(self, task_id: str, task_type: str, status: str = "completed", error: Optional[str] = None):
        """标记任务结束"""
        start_time = None
        with self._task_lock:
            start_time = self._active_tasks.pop(task_id, None)

        if start_time is not None:
            duration_ms = (time.time() - start_time) * 1000
            self._collector.record_task(task_id, task_type, status, duration_ms, error)
            logger.debug(f"任务结束: {task_id}, 耗时: {duration_ms:.2f}ms, 状态: {status}")
        else:
            self._collector.record_task(task_id, task_type, status, error=error)
            logger.debug(f"任务结束: {task_id}, 状态: {status}")


def _create_async_wrapper(func: Callable, endpoint: str, method: str) -> Callable:
    """创建异步监控包装器"""
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        status_code = 200
        error_msg = None

        try:
            result = await func(*args, **kwargs)
            return result
        except Exception as e:
            status_code = 500
            error_msg = str(e)
            raise
        finally:
            duration_ms = (time.time() - start_time) * 1000
            endpoint_path = endpoint or getattr(func, "__endpoint__", "/unknown")
            method_name = method or getattr(func, "__method__", "GET")

            collector = get_metrics_collector()
            collector.record_api_call(endpoint_path, method_name, status_code, duration_ms, error_msg)

            logger.debug(f"API 调用: {method_name} {endpoint_path}, 状态: {status_code}, 耗时: {duration_ms:.2f}ms")

    return wrapper


def _create_sync_wrapper(func: Callable, endpoint: str, method: str) -> Callable:
    """创建同步监控包装器"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        status_code = 200
        error_msg = None

        try:
            result = func(*args, **kwargs)
            return result
        except Exception as e:
            status_code = 500
            error_msg = str(e)
            raise
        finally:
            duration_ms = (time.time() - start_time) * 1000
            endpoint_path = endpoint or getattr(func, "__endpoint__", "/unknown")
            method_name = method or getattr(func, "__method__", "GET")

            collector = get_metrics_collector()
            collector.record_api_call(endpoint_path, method_name, status_code, duration_ms, error_msg)

            logger.debug(f"API 调用: {method_name} {endpoint_path}, 状态: {status_code}, 耗时: {duration_ms:.2f}ms")

    return wrapper


def monitor_api(endpoint: str = None, method: str = "GET"):
    """API 监控装饰器"""
    def decorator(func: Callable) -> Callable:
        # 判断是 async 还是 sync
        if _is_async(func):
            return _create_async_wrapper(func, endpoint, method)
        return _create_sync_wrapper(func, endpoint, method)

    return decorator


def _is_async(func: Callable) -> bool:
    """检查是否为异步函数"""
    import asyncio
    return asyncio.iscoroutinefunction(func)


def monitor_task(task_type: str):
    """任务监控装饰器"""
    def decorator(func: Callable) -> Callable:
        if _is_async(func):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                task_id = kwargs.get("task_id") or f"task_{id(func)}_{time.time()}"
                monitor = get_performance_monitor()

                monitor.start_task(task_id, task_type)
                try:
                    result = await func(*args, **kwargs)
                    monitor.end_task(task_id, task_type, "completed")
                    return result
                except Exception as e:
                    monitor.end_task(task_id, task_type, "failed", str(e))
                    raise

            return async_wrapper
        else:
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                task_id = kwargs.get("task_id") or f"task_{id(func)}_{time.time()}"
                monitor = get_performance_monitor()

                monitor.start_task(task_id, task_type)
                try:
                    result = func(*args, **kwargs)
                    monitor.end_task(task_id, task_type, "completed")
                    return result
                except Exception as e:
                    monitor.end_task(task_id, task_type, "failed", str(e))
                    raise

            return sync_wrapper

    return decorator


def get_performance_monitor() -> PerformanceMonitor:
    """获取性能监控器实例"""
    global _performance_monitor
    if _performance_monitor is None:
        _performance_monitor = PerformanceMonitor()
    return _performance_monitor