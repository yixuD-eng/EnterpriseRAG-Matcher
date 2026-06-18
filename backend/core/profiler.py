"""
性能监控装饰器
"""
import time
import functools
from typing import Callable

from backend.utils.logger import setup_logger

logger = setup_logger("profiler")


def profile(func: Callable = None, *, name: str = None):
    """
    性能分析装饰器

    使用方式:
        @profile
        def my_function():
            pass

        @profile(name="custom_name")
        def my_function():
            pass
    """

    def decorator(f: Callable):
        @functools.wraps(f)
        def wrapper(*args, **kwargs):
            func_name = name or f.__name__
            start_time = time.time()

            try:
                result = f(*args, **kwargs)
                elapsed = time.time() - start_time
                logger.info(f"[PROFILE] {func_name} 执行时间: {elapsed:.3f}s")
                return result
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"[PROFILE] {func_name} 执行失败 ({elapsed:.3f}s): {e}")
                raise

        return wrapper

    if func is None:
        return decorator
    else:
        return decorator(func)


def async_profile(func: Callable = None, *, name: str = None):
    """
    异步性能分析装饰器
    """

    def decorator(f: Callable):
        @functools.wraps(f)
        async def wrapper(*args, **kwargs):
            func_name = name or f.__name__
            start_time = time.time()

            try:
                result = await f(*args, **kwargs)
                elapsed = time.time() - start_time
                logger.info(f"[PROFILE] {func_name} 执行时间: {elapsed:.3f}s")
                return result
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"[PROFILE] {func_name} 执行失败 ({elapsed:.3f}s): {e}")
                raise

        return wrapper

    if