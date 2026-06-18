"""
配置文件
"""
import os
from pathlib import Path
from typing import Literal

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = DATA_DIR / "logs"
CHROMA_DIR = DATA_DIR / "chroma_db"
COMPANY_PRODUCTS_DIR = PROJECT_ROOT / "company_product_datas"
TEST_CUSTOM_PRODUCTS_DIR = PROJECT_ROOT / "Test_custom_product_datas"

# 确保目录存在
for dir_path in [DATA_DIR, LOGS_DIR, CHROMA_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)


class Config:
    """应用配置"""

    # 目录配置
    PROJECT_ROOT = PROJECT_ROOT
    DATA_DIR = DATA_DIR
    LOGS_DIR = LOGS_DIR
    CHROMA_DIR = CHROMA_DIR

    # API 配置
    API_HOST = "0.0.0.0"
    API_PORT = 8000
    API_DEBUG = True

    # Embedding 配置
    EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"
    EMBEDDING_DIMENSION = 1024
    EMBEDDING_BATCH_SIZE = 16
    EMBEDDING_MAX_LENGTH = 512

    # Chroma 配置
    CHROMA_PERSIST_DIRECTORY = str(CHROMA_DIR)
    CHROMA_COLLECTION_NAME = "products"

    # LLM 配置
    LLM_MODEL_SIZES: list[Literal["1.5B", "3B", "7B"]] = ["1.5B", "3B", "7B"]
    LLM_DEFAULT_MODEL = "1.5B"
    LLM_MAX_TOKENS = 1024
    LLM_TEMPERATURE = 0.1

    # 匹配配置
    MATCHING_KEYWORD_WEIGHT = 0.33
    MATCHING_SEMANTIC_WEIGHT = 0.33
    MATCHING_LLM_WEIGHT = 0.34
    MATCHING_THRESHOLD_LOW = 40.0
    MATCHING_THRESHOLD_HIGH = 70.0

    # Excel 解析配置
    EXCEL_PARSER_MAX_ROWS_PER_IMAGE = 50
    EXCEL_PARSER_DPI = 150

    # Vision 模型配置
    VISION_MAX_WORKERS = 4  # 并发处理的最大图片数
    VISION_TIMEOUT = 180    # 单张图片分析超时(秒)
    VISION_MAX_IMAGE_DIMENSION = 1920  # 图片最大尺寸(像素)
    VISION_COMPRESSION_QUALITY = 85    # 图片压缩质量

    # LLM Excel解析配置
    LLM_EXCEL_MODEL = "qwen2.5:7b-16k"  # 默认模型（16k上下文）
    LLM_EXCEL_MAX_TOKENS = 8192
    LLM_EXCEL_TIMEOUT = 300  # 秒
    LLM_EXCEL_MAX_RETRIES = 3
    LLM_EXCEL_BASE_DELAY = 5  # 重试间隔秒

    # 日志配置
    LOG_LEVEL = "DEBUG"
    LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    LOG_FILE_MAX_BYTES = 10 * 1024 * 1024
    LOG_FILE_BACKUP_COUNT = 5

    # 文件上传配置
    UPLOAD_MAX_SIZE = 50 * 1024 * 1024
    ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".txt"}

    # 监控配置
    MONITORING_ENABLED = True
    MONITORING_MAX_RECORDS = 10000
    MONITORING_CACHE_TTL = 10


config = Config()
