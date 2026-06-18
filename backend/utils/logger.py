"""
日志系统配置
"""
import logging
import os
import sys
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.config import config

# 配置根日志记录器
def _setup_root_logger():
    """配置根日志记录器"""
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return
    root_logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

_setup_root_logger()


def setup_logger(name: str) -> logging.Logger:
    """
    配置并返回指定名称的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))
    logger.propagate = False  # 禁用传播到父logger
    logger.handlers.clear()  # 清除已有handlers

    formatter = logging.Formatter(config.LOG_FORMAT)

    # 控制台 Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件 Handler
    log_file = config.LOGS_DIR / f"{name}_{datetime.now().strftime('%Y%m%d')}.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=config.LOG_FILE_MAX_BYTES,
        backupCount=config.LOG_FILE_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """获取日志记录器"""
    return logging.getLogger(name)


def cleanup_old_logs():
    """
    清理旧的日志文件，只保留当天和前一天的文件。
    应该在应用启动时调用。
    """
    if not config.LOGS_DIR.exists():
        return

    today = datetime.now()
    yesterday = today - timedelta(days=1)
    date_pattern = "%Y%m%d"

    today_str = today.strftime(date_pattern)
    yesterday_str = yesterday.strftime(date_pattern)
    keep_dates = {today_str, yesterday_str}

    cleaned_count = 0
    for log_file in config.LOGS_DIR.glob("*.log*"):
        # 提取文件名中的日期部分
        filename = log_file.name
        # 匹配格式：name_YYYYMMDD.log 或 name_YYYYMMDD.log.1 等
        date_match = None
        for part in filename.split("_"):
            if part.replace(".log", "").replace(".log.", "").isdigit() and len(part.replace(".log", "").replace(".log.", "")) == 8:
                date_match = part.replace(".log", "").replace(".log.", "")
                break

        if date_match and date_match not in keep_dates:
            try:
                log_file.unlink()
                cleaned_count += 1
            except Exception as e:
                print(f"清理日志文件失败 {log_file}: {e}")

    # 清理 parse_*.json 文件
    for json_file in config.LOGS_DIR.glob("parse_*.json"):
        filename = json_file.name
        # 匹配格式：parse_YYYYMMDD_HHMMSS.json
        date_match = None
        parts = filename.split("_")
        if len(parts) >= 2:
            date_part = parts[1]  # YYYYMMDD
            if date_part.isdigit() and len(date_part) == 8:
                date_match = date_part

        if date_match and date_match not in keep_dates:
            try:
                json_file.unlink()
                cleaned_count += 1
            except Exception as e:
                print(f"清理解析日志失败 {json_file}: {e}")

    if cleaned_count > 0:
        print(f"日志清理完成: 删除 {cleaned_count} 个旧日志文件")
