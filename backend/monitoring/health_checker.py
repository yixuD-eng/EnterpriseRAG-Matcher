"""
健康检查器
检查系统各组件状态
"""
import time
from typing import Dict, Any, Optional
from dataclasses import dataclass
import threading
import shutil
import httpx

from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("monitoring.health")

_health_checker: Optional["HealthChecker"] = None


@dataclass
class ComponentHealth:
    """组件健康状态"""
    name: str
    status: str  # healthy, unhealthy, unknown
    message: Optional[str] = None
    response_time_ms: Optional[float] = None


class HealthChecker:
    """健康检查器"""

    def __init__(self):
        self._check_cache: Dict[str, tuple[Any, float]] = {}
        self._cache_ttl = 10  # 缓存有效期（秒）
        self._check_lock = threading.Lock()

    def check_all(self) -> Dict[str, Any]:
        """检查所有组件健康状态"""
        # 缓存检查（10秒内有效）
        cache_key = "all_health"
        cached = self._check_cache.get(cache_key)
        if cached and (time.time() - cached[1]) < self._cache_ttl:
            return cached[0]

        components = [
            self.check_disk(),
            self.check_memory(),
            self.check_ollama(),
            self.check_chroma(),
        ]

        overall_status = "healthy"
        if any(c.status == "unhealthy" for c in components):
            overall_status = "degraded"
        if all(c.status == "unhealthy" for c in components):
            overall_status = "unhealthy"

        result = {
            "status": overall_status,
            "timestamp": time.time(),
            "components": {
                c.name: {
                    "status": c.status,
                    "message": c.message,
                    "response_time_ms": c.response_time_ms,
                }
                for c in components
            },
        }

        with self._check_lock:
            self._check_cache[cache_key] = (result, time.time())

        return result

    def check_disk(self) -> ComponentHealth:
        """检查磁盘空间"""
        start = time.time()
        try:
            usage = shutil.disk_usage(config.DATA_DIR)
            total_gb = usage.total / (1024 ** 3)
            used_gb = usage.used / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)
            percent_used = (usage.used / usage.total) * 100

            message = f"总容量: {total_gb:.1f}GB, 已用: {used_gb:.1f}GB, 可用: {free_gb:.1f}GB ({percent_used:.1f}% used)"

            if percent_used > 95:
                status = "unhealthy"
            elif percent_used > 85:
                status = "degraded"
            else:
                status = "healthy"

            return ComponentHealth(
                name="disk",
                status=status,
                message=message,
                response_time_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                name="disk",
                status="unhealthy",
                message=f"检查失败: {str(e)}",
                response_time_ms=(time.time() - start) * 1000,
            )

    def check_memory(self) -> ComponentHealth:
        """检查内存使用"""
        start = time.time()
        try:
            import psutil
            memory = psutil.virtual_memory()
            total_gb = memory.total / (1024 ** 3)
            used_gb = memory.used / (1024 ** 3)
            available_gb = memory.available / (1024 ** 3)
            percent_used = memory.percent

            message = f"总容量: {total_gb:.1f}GB, 已用: {used_gb:.1f}GB, 可用: {available_gb:.1f}GB ({percent_used:.1f}% used)"

            if percent_used > 95:
                status = "unhealthy"
            elif percent_used > 85:
                status = "degraded"
            else:
                status = "healthy"

            return ComponentHealth(
                name="memory",
                status=status,
                message=message,
                response_time_ms=(time.time() - start) * 1000,
            )
        except ImportError:
            return ComponentHealth(
                name="memory",
                status="unknown",
                message="psutil 未安装，无法检查内存",
                response_time_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                name="memory",
                status="unhealthy",
                message=f"检查失败: {str(e)}",
                response_time_ms=(time.time() - start) * 1000,
            )

    def check_ollama(self) -> ComponentHealth:
        """检查 Ollama 服务"""
        start = time.time()
        try:
            import httpx
            with httpx.Client(timeout=5.0) as client:
                response = client.get("http://localhost:11434/api/version")
                response.raise_for_status()
                version = response.json().get("version", "unknown")

            return ComponentHealth(
                name="ollama",
                status="healthy",
                message=f"Ollama 服务运行中，版本: {version}",
                response_time_ms=(time.time() - start) * 1000,
            )
        except httpx.ConnectError:
            return ComponentHealth(
                name="ollama",
                status="unhealthy",
                message="无法连接到 Ollama 服务，请运行: ollama serve",
                response_time_ms=(time.time() - start) * 1000,
            )
        except httpx.TimeoutException:
            return ComponentHealth(
                name="ollama",
                status="unhealthy",
                message="Ollama 服务响应超时",
                response_time_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                name="ollama",
                status="unhealthy",
                message=f"检查失败: {str(e)}",
                response_time_ms=(time.time() - start) * 1000,
            )

    def check_chroma(self) -> ComponentHealth:
        """检查 Chroma 向量数据库"""
        start = time.time()
        try:
            # 尝试导入 chroma 并检查
            from backend.core.vector_store import get_vector_store

            vector_store = get_vector_store()
            collection = vector_store.get_collection()

            count = collection.count()

            return ComponentHealth(
                name="chroma",
                status="healthy",
                message=f"Chroma 向量库正常，集合 '{config.CHROMA_COLLECTION_NAME}' 包含 {count} 条记录",
                response_time_ms=(time.time() - start) * 1000,
            )
        except ImportError:
            return ComponentHealth(
                name="chroma",
                status="unknown",
                message="Chroma 未安装",
                response_time_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                name="chroma",
                status="unhealthy",
                message=f"Chroma 检查失败: {str(e)}",
                response_time_ms=(time.time() - start) * 1000,
            )

    def check_embedding_model(self) -> ComponentHealth:
        """检查 Embedding 模型"""
        start = time.time()
        try:
            from backend.core.embedding import get_embedder

            embedder = get_embedder()
            test_embedding = embedder.encode_single("测试文本")

            return ComponentHealth(
                name="embedding_model",
                status="healthy",
                message=f"Embedding 模型加载正常 (维度: {len(test_embedding)})",
                response_time_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                name="embedding_model",
                status="unhealthy",
                message=f"Embedding 模型检查失败: {str(e)}",
                response_time_ms=(time.time() - start) * 1000,
            )

    def get_component_status(self, component: str) -> ComponentHealth:
        """获取单个组件状态"""
        check_methods = {
            "disk": self.check_disk,
            "memory": self.check_memory,
            "ollama": self.check_ollama,
            "chroma": self.check_chroma,
            "embedding_model": self.check_embedding_model,
        }

        if component in check_methods:
            return check_methods[component]()
        return ComponentHealth(
            name=component,
            status="unknown",
            message=f"未知组件: {component}",
        )

    def clear_cache(self):
        """清除缓存"""
        with self._check_lock:
            self._check_cache.clear()


def get_health_checker() -> HealthChecker:
    """获取健康检查器实例"""
    global _health_checker
    if _health_checker is None:
        _health_checker = HealthChecker()
    return _health_checker