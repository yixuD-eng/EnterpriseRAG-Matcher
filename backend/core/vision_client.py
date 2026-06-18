"""
Vision Language Model Client
优化版：直接处理 Excel 图片，避免长文本问题
"""

import base64
import json
import re
import time
from typing import List, Optional, Iterator, Dict, Any
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO

import requests
from PIL import Image

from backend.utils.logger import setup_logger

logger = setup_logger("vision_client")

# Ollama API配置
OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"

# 图片压缩配置
MAX_IMAGE_DIMENSION = 1920
COMPRESSION_QUALITY = 85


class VisionClient:
    """
    Vision Language Model client for analyzing Excel images.

    优化点：
    1. 智能分页 - 根据 Excel 行数自动分页
    2. 更好的提示词 - 强调 JSON 输出和格式要求
    3. 流式解析支持 - 可以边处理边返回结果
    4. 部分提取 - 即使 JSON 不完整也能提取有效数据
    """

    def __init__(self, model: str = "qwen2.5vl:3b", timeout: int = 300, max_workers: int = 4):
        """
        Initialize VisionClient.

        Args:
            model: Ollama model name
            timeout: Request timeout in seconds (增加到 5 分钟)
            max_workers: Maximum concurrent workers
        """
        self.model = model
        self.timeout = timeout
        self.max_workers = max_workers

    def _prepare_image(self, image_data: bytes) -> str:
        """
        准备图片数据为 base64 字符串。

        Args:
            image_data: 图片字节数据

        Returns:
            Base64 编码的图片字符串
        """
        return base64.b64encode(image_data).decode("utf-8")

    def _resize_image_if_needed(self, img: Image.Image) -> Image.Image:
        """
        如果图片太大则缩小。

        Args:
            img: PIL Image 对象

        Returns:
            处理后的图片
        """
        width, height = img.size
        max_dim = max(width, height)

        if max_dim > MAX_IMAGE_DIMENSION:
            scale = MAX_IMAGE_DIMENSION / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.LANCZOS)
            logger.debug(f"图片缩放: {width}x{height} -> {new_width}x{new_height}")

        return img

    def _image_to_base64(self, img: Image.Image) -> str:
        """
        将 PIL Image 转为 base64 字符串。

        Args:
            img: PIL Image 对象

        Returns:
            Base64 编码字符串
        """
        buffer = BytesIO()
        # 确保是 RGB 模式
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        img.save(buffer, format='JPEG', quality=COMPRESSION_QUALITY, optimize=True)
        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    def analyze_single_image(self, image_path: str) -> List[dict]:
        """
        分析单张 Excel 图片。

        Args:
            image_path: 图片路径

        Returns:
            提取的产品列表
        """
        with open(image_path, "rb") as f:
            image_data = f.read()

        image_base64 = self._prepare_image(image_data)
        prompt = self._build_excel_prompt()
        response = self._call_ollama(image_base64, prompt)

        return self._parse_response(response)

    def analyze_multiple_images(self, image_paths: List[str]) -> List[dict]:
        """
        并行分析多张 Excel 图片。

        Args:
            image_paths: 图片路径列表

        Returns:
            合并后的产品列表
        """
        all_items = []
        total = len(image_paths)

        if total == 0:
            return []

        if total == 1:
            return self.analyze_single_image(image_paths[0])

        logger.info(f"并行处理 {total} 张图片，workers={self.max_workers}")

        with ThreadPoolExecutor(max_workers=min(self.max_workers, total)) as executor:
            future_to_path = {
                executor.submit(self._analyze_with_retry, path, idx, total): path
                for idx, path in enumerate(image_paths)
            }

            for future in as_completed(future_to_path):
                path = future_to_path[future]
                try:
                    items = future.result()
                    if items:
                        all_items.extend(items)
                        logger.info(f"[{len(all_items)}] 累计提取产品数")
                except Exception as e:
                    logger.error(f"处理 {Path(path).name} 失败: {e}")

        # 去重
        result = self._dedupe_items(all_items)
        logger.info(f"视觉解析完成，共 {len(result)} 个产品")
        return result

    def _analyze_with_retry(self, image_path: str, idx: int, total: int) -> List[dict]:
        """
        带重试的分析方法。

        Args:
            image_path: 图片路径
            idx: 索引
            total: 总数

        Returns:
            产品列表
        """
        max_retries = 3
        base_delay = 5

        for attempt in range(max_retries):
            try:
                return self.analyze_single_image(image_path)
            except requests.exceptions.Timeout:
                delay = base_delay * (2 ** attempt)
                logger.warning(f"[{idx+1}/{total}] 超时，{delay}秒后重试 ({attempt+1}/{max_retries})")
                time.sleep(delay)
            except requests.exceptions.RequestException as e:
                if attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)
                    logger.warning(f"[{idx+1}/{total}] 请求失败: {e}，{delay}秒后重试")
                    time.sleep(delay)
                else:
                    logger.error(f"[{idx+1}/{total}] 失败: {e}")
                    raise

        return []

    def _call_ollama(self, image_base64: str, prompt: str) -> str:
        """
        调用 Ollama 视觉 API。

        Args:
            image_base64: Base64 编码的图片
            prompt: 提示词

        Returns:
            模型响应文本
        """
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [image_base64]
                }
            ],
            "stream": False,
            "options": {
                "temperature": 0.1,
            }
        }

        try:
            response = requests.post(
                OLLAMA_CHAT_URL,
                json=payload,
                timeout=self.timeout
            )
            response.raise_for_status()
            result = response.json()
            return result.get("message", {}).get("content", "")

        except requests.exceptions.Timeout:
            logger.warning(f"Ollama 请求超时 (model: {self.model})")
            raise
        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama 请求失败: {e}")
            raise

    def _build_excel_prompt(self) -> str:
        """
        构建 Excel 分析提示词。

        优化点：
        1. 明确 JSON 输出格式
        2. 强调不遗漏任何产品
        3. 说明如何处理表格结构
        """
        return """你是一个专业的 Excel 表格数据提取专家。

图片是一张 Excel 表格的截图，显示客户招标需求。

## 你的任务
1. 仔细识别表格中的所有产品/标项
2. 每个产品需要提取：产品名称、技术参数
3. 技术参数要完整保留，不要省略

## 表格特征
- 可能包含表头行（序号、符号标识、技术要求名称、技术参数...）
- 产品行通常用 ★ 或数字序号标记
- 同一产品可能有多个参数行，需要合并

## 输出要求 - 重要！！
1. 只返回 JSON 数组，不要任何解释
2. JSON 格式：[{"name": "产品名", "tech_params": "完整技术参数"}]
3. 不要在 tech_params 中省略任何内容
4. 如果不确定参数归属，标注"见下方详细描述"

## 示例输出
[{"name": "智慧录播一体机", "tech_params": "1. 采用一体化硬件设计，嵌入式Linux操作系统... 2. 配备不少于8核ARM处理器..."}]

现在分析图片并输出 JSON："""

    def _parse_response(self, response: str) -> List[dict]:
        """
        解析模型响应。

        优化点：支持部分 JSON 提取，即使响应不完整也能提取有效数据
        """
        if not response:
            return []

        # 尝试提取 JSON
        items = self._extract_json(response)
        if items:
            return items

        # 尝试部分提取
        logger.warning("JSON 解析失败，尝试部分提取...")
        return self._partial_extract(response)

    def _extract_json(self, response: str) -> Optional[List[dict]]:
        """
        从响应中提取 JSON 数组。

        Args:
            response: 模型响应

        Returns:
            产品列表或 None
        """
        try:
            # 尝试 ``` json ... ``` 格式
            json_match = re.search(r'```(?:json)?\s*(\[[\s\S]*?\])\s*```', response)
            if json_match:
                json_str = json_match.group(1)
            else:
                # 尝试直接找 [ ... ]
                json_match = re.search(r'(\[[\s\S]*\])', response)
                if json_match:
                    json_str = json_match.group(1)
                else:
                    json_str = response.strip()

            # 清理
            json_str = re.sub(r'^```\w*\n?', '', json_str)
            json_str = re.sub(r'\n?```$', '', json_str)
            json_str = json_str.strip()

            items = json.loads(json_str)
            if isinstance(items, list):
                valid_items = []
                for item in items:
                    if isinstance(item, dict) and item.get('name'):
                        valid_items.append({
                            'name': str(item['name']).strip(),
                            'tech_params': str(item.get('tech_params', '')).strip()
                        })
                return valid_items

        except (json.JSONDecodeError, AttributeError) as e:
            logger.debug(f"JSON 提取失败: {e}")

        return None

    def _partial_extract(self, response: str) -> List[dict]:
        """
        部分提取：当 JSON 不完整时使用。

        从响应中提取可能的产品信息。
        """
        items = []

        # 尝试匹配 "name": "xxx" 或 'name': 'xxx' 模式
        name_pattern = r'["\']?name["\']?\s*[:＝]\s*["\']([^"\']+)["\']'
        names = re.findall(name_pattern, response)

        # 尝试匹配 "tech_params": "xxx" 或 tech_params 内容
        params_pattern = r'["\']?tech_params["\']?\s*[:＝]\s*["\']([^"\']+)["\']'
        params_list = re.findall(params_pattern, response)

        # 组合
        for i, name in enumerate(names):
            tech_params = params_list[i] if i < len(params_list) else ""
            items.append({
                'name': name.strip(),
                'tech_params': tech_params.strip()
            })

        if items:
            logger.info(f"部分提取成功: {len(items)} 个产品")
            return items

        # 最后尝试：提取所有引号内的文本作为产品名
        quote_pattern = r'["\']([^"\']{4,30})["\']'
        candidates = re.findall(quote_pattern, response)
        for candidate in candidates:
            if any(keyword in candidate for keyword in ['系统', '软件', '设备', '模块', '平台', '终端']):
                items.append({
                    'name': candidate,
                    'tech_params': ''
                })

        return items

    def _dedupe_items(self, items: List[dict]) -> List[dict]:
        """
        基于产品名称去重。

        Args:
            items: 原始产品列表

        Returns:
            去重后的列表
        """
        seen = {}
        result = []

        for item in items:
            name = item.get("name", "").strip()
            if not name:
                continue

            # 标准化名称
            normalized = re.sub(r'[\s★☆]+', '', name)

            if normalized not in seen:
                seen[normalized] = len(result)
                result.append(item)
            else:
                # 合并技术参数
                existing_idx = seen[normalized]
                existing = result[existing_idx]
                new_params = item.get('tech_params', '')

                if new_params and existing.get('tech_params'):
                    # 合并但不重复
                    if new_params not in existing['tech_params']:
                        existing['tech_params'] += '\n' + new_params
                elif new_params:
                    existing['tech_params'] = new_params

        return result


# 便捷函数
def analyze_excel_images(
    image_paths: List[str],
    model: str = "qwen2.5vl:3b",
    max_workers: int = 4
) -> List[dict]:
    """
    便捷函数：分析多张 Excel 图片。

    Args:
        image_paths: 图片路径列表
        model: Ollama 模型名
        max_workers: 最大并发数

    Returns:
        产品列表
    """
    client = VisionClient(model=model, max_workers=max_workers)
    return client.analyze_multiple_images(image_paths)
