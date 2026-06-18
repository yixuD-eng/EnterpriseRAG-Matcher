"""
文件上传服务 - 异步版本
"""
import os
import tempfile
import json
import asyncio
from datetime import datetime
from typing import Optional, Dict, Any, List
from pathlib import Path
from fastapi import UploadFile

from backend.models.customer_requirement import CustomerRequirement
from backend.core.excel_parser import ExcelParser
from backend.core.task_manager import task_manager, TaskStatus
from backend.utils.logger import setup_logger

logger = setup_logger("service.upload")

# 解析日志目录
PARSE_LOG_DIR = Path("data/logs")


class UploadService:
    """文件上传服务 - 支持异步任务"""

    def __init__(self):
        self._parser = ExcelParser()
        PARSE_LOG_DIR.mkdir(parents=True, exist_ok=True)
        # P2-2: 反馈服务延迟导入，避免循环依赖
        self._feedback_service = None

    def _get_feedback_service(self):
        """P2-2: 懒加载反馈服务（避免循环导入）"""
        if self._feedback_service is None:
            from backend.services.feedback_service import get_feedback_service
            self._feedback_service = get_feedback_service()
        return self._feedback_service

    async def create_parse_task(
        self,
        file: UploadFile,
        parse_method: str = "smart",
        ai_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        创建解析任务（立即返回 task_id）

        Args:
            file: 上传的文件
            parse_method: 解析方式
            ai_model: AI 模型

        Returns:
            包含 task_id 的响应
        """
        # 保存临时文件
        with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        # 创建任务
        task_id = task_manager.create_task()

        # 保存文件路径到任务（用于后台处理）
        task = task_manager.get_task(task_id)
        task.filepath = tmp_path
        task.filename = file.filename
        task.parse_method = parse_method
        task.ai_model = ai_model

        # P2-2: 查询历史学习规则 → 决定是否覆盖 parse_method
        recommended_method = parse_method
        rule_matched = None
        try:
            fb = self._get_feedback_service()
            rec_method, _boost = fb.get_recommended_method(file.filename or "")
            # 仅在用户选择默认 "smart" 或 "text" 时才采用推荐
            if parse_method in ("smart", "text") and rec_method != parse_method:
                # 如果历史规则建议换方法 → 采用推荐
                template = fb._extract_filename_template(file.filename or "")
                for rule in fb._extraction_rules:
                    if rule.source_template == template:
                        recommended_method = rule.prefer_method
                        rule_matched = rule.rule_id
                        break
        except Exception as e:
            logger.debug(f"  [p2-2] 推荐方法查询失败，使用原方法: {e}")

        if rule_matched:
            task.parse_method = recommended_method
            logger.info(
                f"  [p2-2 learned-rule] 文件 {file.filename} 匹配规则 {rule_matched}，"
                f"采用推荐方法: {recommended_method}"
            )

        # 启动后台处理
        asyncio.create_task(self._run_parse_task_background(task_id))

        logger.info(f"创建解析任务: {task_id}, 文件: {file.filename}, 方法: {task.parse_method}")

        return {
            "task_id": task_id,
            "status": "pending",
            "message": "任务已创建，正在处理中",
            "parse_method": task.parse_method,
            "rule_applied": rule_matched,
        }

    async def _run_parse_task_background(self, task_id: str):
        """后台运行解析任务"""
        task = task_manager.get_task(task_id)
        if not task:
            logger.error(f"任务不存在: {task_id}")
            return

        try:
            task_manager.start_task(task_id)

            filepath = task.filepath
            parse_method = task.parse_method
            ai_model = task.ai_model

            logger.info(f"开始后台解析: {task_id}, 方法: {parse_method}")

            if parse_method == "ai":
                requirements = await self._parse_with_ai(filepath, ai_model)
            elif parse_method in ("text", "text_chunked"):
                # 默认使用分块解析
                parse_mode = "chunked"
                requirements = self._parse_with_text_model(filepath, ai_model, parse_mode, task_id)
            else:
                requirements = self._parser.parse_customer_requirement(filepath)

            # 记录解析日志
            self._log_parsing_result(task.filename or "unknown", parse_method, requirements)

            # P2-2: 记录抽取元数据（用于后续反馈对照）
            try:
                fb = self._get_feedback_service()
                products_meta = [
                    {
                        "name": req.name,
                        "tech_params": req.tech_params,
                        "quantity": req.quantity,
                        "unit": req.unit,
                        "notes": req.notes,
                    }
                    for req in requirements
                ]
                fb.record_extraction_metadata(
                    task_id=task_id,
                    parse_method=parse_method,
                    filename=task.filename or "unknown",
                    products=products_meta,
                )
            except Exception as e:
                logger.warning(f"  [p2-2] 记录抽取元数据失败: {e}")

            # 完成任务
            task_manager.complete_task(
                task_id,
                result={
                    "filename": task.filename,
                    "parse_method": parse_method,
                    "total": len(requirements),
                    "items": [
                        {
                            "name": req.name,
                            "tech_params": req.tech_params,
                            "quantity": req.quantity,
                            "unit": req.unit,
                            "notes": req.notes,
                        }
                        for req in requirements
                    ],
                }
            )

        except Exception as e:
            logger.error(f"后台解析失败: {task_id}, 错误: {e}")
            task_manager.fail_task(task_id, str(e))

        finally:
            # 清理临时文件
            try:
                if hasattr(task, 'filepath') and os.path.exists(task.filepath):
                    os.unlink(task.filepath)
            except Exception:
                pass

    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        task = task_manager.get_task(task_id)
        if not task:
            return None

        return {
            "task_id": task.task_id,
            "status": task.status.value,
            "progress": task.progress,
            "total_chunks": task.total_chunks,
            "completed_chunks": task.completed_chunks,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        }

    def get_task_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务结果"""
        task = task_manager.get_task(task_id)
        if not task:
            return None

        if task.status == TaskStatus.PENDING or task.status == TaskStatus.RUNNING:
            return None

        if task.status == TaskStatus.FAILED:
            return {
                "status": "failed",
                "error": task.error,
            }

        return task.result

    def _log_parsing_result(self, filename: str, parse_method: str, requirements: list):
        """记录解析结果到日志文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_filename = f"parse_{timestamp}.json"
        log_path = PARSE_LOG_DIR / log_filename

        log_data = {
            "timestamp": datetime.now().isoformat(),
            "filename": filename,
            "parse_method": parse_method,
            "total": len(requirements),
            "items": [
                {
                    "name": req.name,
                    "tech_params": req.tech_params,
                    "quantity": req.quantity,
                    "unit": req.unit,
                    "notes": req.notes,
                }
                for req in requirements
            ],
        }

        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)

        logger.info(f"解析结果已记录: {log_path}")

    async def _parse_with_ai(self, filepath: str, ai_model: Optional[str]) -> List[CustomerRequirement]:
        """使用 AI 视觉解析 Excel（qwen2.5vl）"""
        from backend.core.excel_image_exporter import export_excel_to_images
        from backend.core.vision_client import VisionClient
        from backend.config import config

        logger.info(f"开始 AI 视觉解析: {filepath}")
        logger.info(f"使用模型: {ai_model or 'qwen2.5vl:3b'}")

        # 1. Excel 转图片
        logger.info("步骤1: 将Excel转换为图片...")
        try:
            image_paths = export_excel_to_images(
                filepath,
                dpi=config.EXCEL_PARSER_DPI,
                max_rows_per_page=config.EXCEL_PARSER_MAX_ROWS_PER_IMAGE
            )
            logger.info(f"  成功转换 {len(image_paths)} 张图片")
        except Exception as e:
            logger.error(f"  Excel转图片失败: {e}")
            raise Exception(f"Excel转图片失败: {e}")

        if not image_paths:
            logger.warning("未生成任何图片")
            return []

        # 2. 调用视觉大模型分析图片
        logger.info("步骤2: 调用视觉大模型分析图片...")
        model = ai_model or "qwen2.5vl:3b"
        try:
            vision_client = VisionClient(
                model=model,
                timeout=180,
                max_workers=config.VISION_MAX_WORKERS
            )
            items = vision_client.analyze_multiple_images(image_paths)
            logger.info(f"  视觉分析完成，提取 {len(items)} 条数据")

            for idx, item in enumerate(items, 1):
                logger.info(f"    [{idx}] {item.get('name', 'N/A')}")

        except Exception as e:
            logger.error(f"  视觉分析失败: {e}")
            raise Exception(f"视觉分析失败: {e}")

        # 3. 转换为 CustomerRequirement 对象
        requirements = []
        for item in items:
            try:
                req = CustomerRequirement(
                    name=item.get("name", ""),
                    tech_params=item.get("tech_params", ""),
                )
                if req.name:
                    requirements.append(req)
            except Exception as e:
                logger.warning(f"  解析产品数据失败: {e}")
                continue

        logger.info(f"AI视觉解析完成: {len(requirements)} 条")
        return requirements

    def _parse_with_text_model(
        self,
        filepath: str,
        ai_model: Optional[str],
        parse_mode: str = "direct",
        task_id: Optional[str] = None
    ) -> List[CustomerRequirement]:
        """
        使用 LLM 解析 Excel（qwen2.5）

        Args:
            filepath: Excel 文件路径
            ai_model: AI 模型名称
            parse_mode: 解析模式 ("direct", "chunked", "streaming")
            task_id: 任务ID（用于更新进度）
        """
        from backend.core.text_client import TextClient

        logger.info(f"开始 LLM 解析: {filepath}, 模式: {parse_mode}")

        model = ai_model or "qwen2.5:1.5b"
        logger.info(f"使用模型: {model}")

        logger.info("步骤1: 将Excel转换为文本...")
        try:
            text_client = TextClient(model=model, timeout=600, task_id=task_id)
            items = text_client.parse_excel_file(filepath, parse_mode=parse_mode)
            logger.info(f"  LLM 解析完成，提取 {len(items)} 条数据")

            for idx, item in enumerate(items, 1):
                logger.info(f"    [{idx}] {item.get('name', 'N/A')}")

        except Exception as e:
            logger.error(f"  LLM 解析失败: {e}")
            raise Exception(f"LLM 解析失败: {e}")

        requirements = []
        for item in items:
            try:
                req = CustomerRequirement(
                    name=item.get("name", ""),
                    tech_params=item.get("tech_params", ""),
                )
                if req.name:
                    requirements.append(req)
            except Exception as e:
                logger.warning(f"  解析产品数据失败: {e}")
                continue

        logger.info(f"LLM 解析完成: {len(requirements)} 条")
        return requirements

    def parse_text(self, text: str, product_name: Optional[str] = None) -> Dict[str, Any]:
        """解析文本输入"""
        requirements = self._parser.parse_text(text, product_name)

        return {
            "source": "text",
            "total": len(requirements),
            "items": requirements,
        }


# 导出单例
upload_service = UploadService()
