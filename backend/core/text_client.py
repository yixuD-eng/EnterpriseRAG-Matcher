"""
Excel 产品提取器 - 基于 LLM 两步法架构
1. Schema 自发现：让 LLM 先看懂表格结构
2. 精准抽取：基于 schema 提取产品名称和技术参数
3. 校验对齐：验证名称-参数配对完整性

核心设计：先理解结构，再抽取内容（避免硬编码列名）
"""

import json
import re
import time
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from backend.utils.logger import setup_logger
from backend.config import config

logger = setup_logger("text_client")

# Ollama API configuration
OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"

# 内置常量
MAX_RETRIES = 3
BASE_DELAY = 5


# ==================== Prompt 模板 ====================

SCHEMA_ANALYSIS_PROMPT = """你是一个专业的Excel数据解析专家。请分析下方的Markdown表格，识别其结构。

## 任务要求
1. 判断哪一行是真正的表头（字段名）
2. 识别"产品名称"所在的列（可能是"型号"、"产品"、"名称"、"品名"、"标的名称"、"系统名称"、"一级模块"等）
3. 识别"技术参数"相关的列（可能是"参数"、"规格"、"配置"、"技术指标"、"技术参数与性能指标"、"功能清单"、"三级模块"等，可能有多列）
4. 判断数据是否存在多行合并（一个产品对应多行参数）
5. 如果有多个 Sheet 的数据，先识别哪个 Sheet 包含产品信息

## 输出格式（严格JSON）
```json
{{
  "header_row_index": 1,
  "product_name_column": "B",
  "product_name_candidates": ["B列-产品型号", "C列-产品名称"],
  "tech_param_columns": ["D列-规格参数", "E列-技术指标"],
  "has_merged_products": false,
  "data_start_row": 3,
  "notes": "表头在第2行，B列为产品名称，D/E列为参数"
}}
```

## 表格数据
{markdown_table}

## 注意事项
- 如果参数分散在多列，请全部列出
- 如果存在合并单元格导致产品名只在第一行出现，请标记 has_merged_products 为 true
- 列标识使用 A/B/C... 字母
- 如果多个 Sheet，请只分析当前这个 Markdown 表格
"""

EXTRACTION_PROMPT = """你是一个精准的数据抽取助手。基于已识别的表格结构，请抽取所有产品的"产品名称"和"技术参数"。

## 已识别的表格结构
{schema_analysis}

## 抽取规则
1. **产品名称**：提取最具体的产品标识（型号/名称/系统名/模块名），不要包含类别总称
2. **技术参数**：提取所有与技术相关的数值、规格、配置、功能描述信息
3. **一一对应**：确保每个产品名称都有对应的技术参数，不丢失数据
4. **多行合并处理**：如果同一产品有多行参数，请合并到该产品的参数列表中
5. **空值处理**：如果某参数为空，使用 null 表示，不要编造

## 输出格式（严格JSON数组）
```json
[
  {{
    "name": "产品名称",
    "tech_params": "技术参数文本",
    "confidence": 0.95,
    "source_row": 5
  }}
]
```

## 表格数据（从第{data_start_row}行开始）
{data_rows}

## 严格要求
- 必须输出标准 JSON，不要包含任何解释文字
- 每个产品必须独立成对象
- 如果参数是长文本，保留在 tech_params 中
- 使用中文输出
"""


# ==================== Excel 预处理模块 ====================

class ExcelPreprocessor:
    """将任意 Excel 转为 LLM 易理解的 Markdown 表格，保留结构线索"""

    def __init__(self, max_rows: int = 5000, max_cols: int = 256):
        """max_rows 用于 Schema 分析的样本行数（控制 Markdown 大小）
        默认 5000 行 × 256 列：覆盖横向超宽报价表（实际项目最大 255 列）"""
        self.max_rows = max_rows
        self.max_cols = max_cols

    def load_excel(self, file_path: str) -> List[Dict]:
        """读取所有 Sheet，返回结构化描述"""
        wb = openpyxl.load_workbook(file_path, data_only=True)
        sheets_info = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            info = self._analyze_sheet(ws, sheet_name)
            sheets_info.append(info)

        wb.close()
        return sheets_info

    def _analyze_sheet(self, ws, sheet_name: str) -> Dict:
        """分析单个 Sheet 的有效数据区域和表头"""
        min_row, max_row = ws.min_row, min(ws.max_row, self.max_rows)
        min_col, max_col = ws.min_column, min(ws.max_column, self.max_cols)

        merged_ranges = list(ws.merged_cells.ranges)

        header_candidates = []
        for row in ws.iter_rows(min_row=min_row, max_row=min(min_row + 4, max_row),
                                 min_col=min_col, max_col=max_col, values_only=False):
            header_candidates.append([cell.value for cell in row])

        data_samples = []
        data_start = min_row + 4
        for row in ws.iter_rows(min_row=data_start, max_row=min(data_start + 10, max_row),
                                min_col=min_col, max_col=max_col, values_only=True):
            if any(v is not None for v in row):
                data_samples.append(row)

        markdown = self._to_markdown(ws, min_row, min(min_row + self.max_rows, max_row),
                                     min_col, max_col, merged_ranges)

        return {
            "sheet_name": sheet_name,
            "dimensions": f"{max_row}行 × {max_col}列",
            "min_row": min_row,
            "max_row": max_row,
            "min_col": min_col,
            "max_col": max_col,
            "header_candidates": header_candidates,
            "data_samples": data_samples,
            "markdown_preview": markdown,
            "merged_cells_hint": [str(m) for m in merged_ranges[:5]],
            "ws": ws  # 保留worksheet引用用于分块提取
        }

    def _to_markdown(self, ws, start_row, end_row, start_col, end_col, merged_ranges) -> str:
        """生成 Markdown 表格，保留合并单元格信息"""
        lines = []

        if merged_ranges:
            lines.append("<!-- 合并单元格区域: " + ", ".join([str(m) for m in merged_ranges[:3]]) + " -->")

        header_row = []
        for col in range(start_col, end_col + 1):
            cell = ws.cell(row=start_row, column=col)
            val = cell.value if cell.value is not None else ""
            header_row.append(str(val).replace("|", "\\|"))
        lines.append("| " + " | ".join(header_row) + " |")
        lines.append("| " + " | ".join(["---"] * len(header_row)) + " |")

        for row_idx in range(start_row + 1, end_row + 1):
            row_data = []
            for col in range(start_col, end_col + 1):
                cell = ws.cell(row=row_idx, column=col)
                val = cell.value
                display = str(val).replace("|", "\\|").replace("\n", " ") if val is not None else "∅"
                row_data.append(display)
            lines.append("| " + " | ".join(row_data) + " |")

        return "\n".join(lines)


# ==================== LLM 调用封装 ====================

class QwenExcelExtractor:
    def __init__(self, model: str = None, timeout: int = None):
        self.model = model or config.LLM_EXCEL_MODEL
        self.timeout = timeout or config.LLM_EXCEL_TIMEOUT
        # P0-1 改造：列宽 20 -> 256，行 500 -> 5000，适配横向超宽报价表
        self.preprocessor = ExcelPreprocessor(max_rows=5000, max_cols=256)

    def _call_llm(self, prompt: str, timeout: int = None, stream_callback=None) -> str:
        """调用 Ollama API - 支持流式响应"""
        timeout = timeout or self.timeout

        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "stream": stream_callback is not None,
            "options": {
                "temperature": 0.1,
                "num_predict": config.LLM_EXCEL_MAX_TOKENS,
            }
        }

        for attempt in range(MAX_RETRIES):
            try:
                import requests as req
                if stream_callback:
                    # 流式响应
                    response = req.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout, stream=True)
                    response.raise_for_status()
                    full_content = ""
                    for line in response.iter_lines():
                        if line:
                            try:
                                data = json.loads(line.decode('utf-8'))
                                content = data.get("message", {}).get("content", "")
                                if content:
                                    full_content += content
                                    stream_callback(content)
                            except:
                                continue
                    logger.info(f"  LLM响应完成: {len(full_content)} 字符")
                    return full_content
                else:
                    # 非流式响应
                    response = req.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout)
                    response.raise_for_status()
                    result = response.json()
                    content = result.get("message", {}).get("content", "")
                    logger.info(f"  LLM响应前200字符: {content[:200] if content else '空'}")
                    return content

            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    delay = BASE_DELAY * (2 ** attempt)
                    logger.warning(f"  请求失败: {e}，{delay}秒后重试")
                    time.sleep(delay)
                else:
                    logger.error(f"  请求失败: {e}")
                    raise

        return ""

    def _extract_json(self, text: str) -> Any:
        """从 LLM 输出中提取 JSON"""
        patterns = [
            r"```json\s*([\s\S]*?)\s*```",
            r"```\s*([\s\S]*?)\s*```",
            r"(\[[\s\S]*\])",
            r"(\{[\s\S]*\})"
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                try:
                    return json.loads(match.group(1))
                except:
                    continue
        try:
            return json.loads(text)
        except:
            return None

    # ==================== P1-5: 自动表头/列结构检测（不依赖 LLM）====================

    # 产品名列的关键词白名单（按优先级匹配）
    _PRODUCT_COL_PATTERNS = [
        "产品名称", "标的名称", "设备名称", "货物名称", "模块名称",
        "一级模块", "系统名称", "设备或材料名称", "型号", "产品",
        "名称", "设备", "材料", "模块", "标的",
    ]
    # 技术参数列的关键词白名单
    _TECH_COL_PATTERNS = [
        "技术参数与性能指标", "技术参数", "规格参数", "技术指标",
        "规格型号", "规格", "参数", "配置", "指标",
        "功能清单", "三级模块", "功能要求", "技术要求", "说明",
        "描述", "内容", "要求",
    ]

    def _auto_detect_structure(self, sheet_info: Dict) -> Dict:
        """P1-5: 用 openpyxl 检测表头行、产品列、参数列、合并区（零 LLM 调用）

        返回 schema dict（含 confidence 字段）, 调用方根据 confidence 决定是否需要 LLM 兜底
        """
        ws = sheet_info["ws"]
        min_row = sheet_info["min_row"]
        max_row = min(min_row + 30, sheet_info["max_row"])  # 只看前 30 行
        min_col = sheet_info["min_col"]
        max_col = sheet_info["max_col"]

        # 1. 检测表头行：找加粗/有填充色且文本密度高的行
        header_row = None
        for row_idx in range(min_row, max_row + 1):
            bold_count = 0
            fill_count = 0
            non_empty = 0
            for col in range(min_col, max_col + 1):
                cell = ws.cell(row=row_idx, column=col)
                val = cell.value
                if val is not None and str(val).strip():
                    non_empty += 1
                if cell.font and cell.font.bold:
                    bold_count += 1
                if cell.fill and cell.fill.fgColor and cell.fill.fgColor.rgb not in (None, "00000000", "FFFFFFFF"):
                    fill_count += 1
            # 启发式：>=2 列加粗 或 >=2 列有填充色 且 非空>=3
            if (bold_count >= 2 or fill_count >= 2) and non_empty >= 3:
                header_row = row_idx
                break

        # 兜底：前 5 行任一文本密度高的行作为表头
        if not header_row:
            for row_idx in range(min_row, min(min_row + 5, max_row + 1)):
                non_empty = sum(
                    1 for col in range(min_col, max_col + 1)
                    if ws.cell(row=row_idx, column=col).value not in (None, "")
                )
                if non_empty >= 3:
                    header_row = row_idx
                    break

        if not header_row:
            return {"confidence": 0.0, "method": "auto_failed"}

        # 2. 读取表头值
        header_values = []
        for col in range(min_col, max_col + 1):
            cell = ws.cell(row=header_row, column=col)
            header_values.append(str(cell.value or "").strip())

        # 3. 检测产品名列（按 _PRODUCT_COL_PATTERNS 优先级匹配）
        product_col_idx = None
        for pattern in self._PRODUCT_COL_PATTERNS:
            for i, h in enumerate(header_values):
                if pattern in h:
                    product_col_idx = min_col + i
                    break
            if product_col_idx:
                break

        # 4. 检测技术参数列
        tech_col_idx = None
        for pattern in self._TECH_COL_PATTERNS:
            for i, h in enumerate(header_values):
                if pattern in h:
                    tech_col_idx = min_col + i
                    break
            if tech_col_idx:
                break

        # 5. 合并单元格：在产品列上有 >=3 行合并 = 主键列有合并
        merged_in_product_col = False
        for mr in ws.merged_cells.ranges:
            if product_col_idx and mr.min_col <= product_col_idx <= mr.max_col:
                if mr.max_row - mr.min_row >= 2:
                    merged_in_product_col = True
                    break

        # 6. 计算置信度
        confidence = 0.0
        if product_col_idx:
            confidence += 0.4
        if tech_col_idx:
            confidence += 0.4
        if header_row:
            confidence += 0.2

        logger.info(
            f"  [auto-detect] 表头={header_row}, 产品列={get_column_letter(product_col_idx) if product_col_idx else '?'}, "
            f"参数列={get_column_letter(tech_col_idx) if tech_col_idx else '?'}, merged={merged_in_product_col}, "
            f"confidence={confidence:.2f}"
        )

        return {
            "header_row_index": header_row - min_row + 1,
            "header_row_abs": header_row,
            "product_name_column": get_column_letter(product_col_idx) if product_col_idx else None,
            "product_col_idx": product_col_idx,
            "tech_param_columns": [get_column_letter(tech_col_idx)] if tech_col_idx else [],
            "tech_col_idx": tech_col_idx,
            "has_merged_products": merged_in_product_col,
            "confidence": confidence,
            "method": "auto",
        }

    # ==================== P0-4: forward-fill 收集（解决合并 bug）====================

    def _collect_rows_with_forward_fill(self, sheet_info: Dict, schema: Dict) -> List[Dict]:
        """P0-4: 收集所有数据行,对产品名做 forward-fill（处理合并单元格）

        与原 extract_products 内联状态机不同:这里是独立方法,
        所有抽取路径（LLM/fallback/legacy）共享,不再因状态丢失导致合并 bug
        """
        ws = sheet_info["ws"]
        min_row = sheet_info["min_row"]
        max_row = sheet_info["max_row"]
        min_col = sheet_info["min_col"]
        max_col = sheet_info["max_col"]

        product_col_idx = schema.get("product_col_idx") or self._column_letter_to_index(
            schema.get("product_name_column", "B")
        )
        tech_col_idx = schema.get("tech_col_idx") or self._column_letter_to_index(
            (schema.get("tech_param_columns") or ["D"])[0]
        )

        # 表头行：auto-detect 给了绝对行号；LLM schema 给的是相对偏移
        header_row = schema.get("header_row_abs")
        if not header_row:
            header_row = min_row + max(0, schema.get("header_row_index", 1) - 1)
        data_start = header_row + 1

        rows = []
        current_product = ""
        current_module = ""
        in_bid_section = False  # 是否在"标的名称：XXX"产品区内

        for row_idx in range(data_start, max_row + 1):
            row_data = []
            for col in range(min_col, max_col + 1):
                cell = ws.cell(row=row_idx, column=col)
                val = cell.value
                row_data.append(str(val).strip() if val is not None else "")

            # 跳过全空行
            if not any(c and c != "∅" for c in row_data):
                continue

            a = row_data[0] if row_data else ""
            b = row_data[1] if len(row_data) > 1 else ""

            # "标的名称："或"产品名称："模式：开始新产品
            if ("标的名称：" in a or "产品名称：" in a) and len(row_data) > 0:
                in_bid_section = True
                sep = "：" if "：" in a else ":"
                parts = a.split(sep)
                if len(parts) >= 2:
                    current_product = parts[1].strip()
                current_module = b if b else current_module
                continue

            # 分组标题（机房部署 / 教室端部署 等）
            if self._is_section_header(a, b, row_data):
                current_module = b if b else a
                continue

            # 产品名列 forward-fill
            if product_col_idx - 1 < len(row_data):
                cell_val = row_data[product_col_idx - 1]
                if cell_val and cell_val != "∅":
                    current_product = cell_val

            # 技术参数列取值
            tech_val = ""
            if tech_col_idx - 1 < len(row_data):
                tech_val = row_data[tech_col_idx - 1]

            if not tech_val or tech_val == "∅":
                continue

            # 必须有产品名（forward-fill 后）才能产出
            if not current_product:
                continue

            rows.append({
                "row": row_idx,
                "module": current_module,
                "product_name": current_product,
                "tech_params": tech_val,
            })

        logger.info(f"  [forward-fill] 收集到 {len(rows)} 条数据行 (header_row={header_row}, in_bid_section={in_bid_section})")
        return rows

    # ==================== P0-2: 分块并行 LLM 抽取 ====================

    def _chunk_extract(
        self,
        rows: List[Dict],
        schema: Dict,
        chunk_size: int = 30,
        max_workers: int = 4,
        timeout_per_chunk: int = 120,
    ) -> List[Dict]:
        """P0-2: 把行切成 chunk,多路并发调 LLM,然后按产品名合并

        关键改造:
        - 每 chunk 仅 30 行,prompt 控制在 5KB 以内,7b-16k 通常 20-60s 完成
        - ThreadPoolExecutor(4) 并发,总耗时 = ceil(N/chunk_size) × 单块耗时 / 4
        - 不再 30/40/80 字符截断字段
        """
        if not rows:
            return []

        chunks = [rows[i : i + chunk_size] for i in range(0, len(rows), chunk_size)]
        total_chunks = len(chunks)
        logger.info(f"  [chunk-extract] 分 {total_chunks} 个 chunk × {chunk_size} 行, 并发 {max_workers}")

        all_results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_idx = {
                executor.submit(self._extract_chunk, chunk, schema, idx, total_chunks): idx
                for idx, chunk in enumerate(chunks)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    chunk_results = future.result()
                    logger.info(f"    chunk {idx + 1}/{total_chunks} 返回 {len(chunk_results)} 条")
                    all_results.extend(chunk_results)
                except Exception as e:
                    logger.warning(f"    chunk {idx + 1} 失败: {e}")

        return self._merge_by_product(all_results)

    def _extract_chunk(self, chunk: List[Dict], schema: Dict, idx: int, total: int) -> List[Dict]:
        """单 chunk LLM 抽取 - 小 prompt 快返回"""
        data_lines = []
        for r in chunk:
            # 不再截断字段
            data_lines.append(
                f"{r['row']}|{r['module']}|{r['product_name']}|{r['tech_params']}"
            )
        data_str = "\n".join(data_lines)

        product_col = schema.get("product_name_column", "B")
        tech_col = (schema.get("tech_param_columns") or ["D"])[0]

        prompt = f"""你是产品数据抽取助手。从以下Excel数据中提取每个产品功能项。

数据格式: 行号|模块|产品名称|技术参数

规则:
1. 每行是一条产品参数,保持原样
2. 如果某行的"产品名称"为空或与上一行相同,沿用上一行的产品名
3. 技术参数保持完整,不要截断、不要总结、不要改写
4. 直接输出 JSON 数组,不要任何解释文字

输出格式:
[
  {{"name": "完整产品名(可包含模块前缀)", "tech_params": "完整技术参数原文", "source_row": 行号}}
]

数据(第 {idx + 1}/{total} 块,产品列={product_col},参数列={tech_col}):
{data_str}
"""
        try:
            response = self._call_llm(prompt, timeout=120)
            if not response:
                return []
            json_match = re.search(r"\[.*\]", response, re.DOTALL)
            if not json_match:
                return []
            results = json.loads(json_match.group())
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.warning(f"    chunk {idx + 1} LLM 调用失败: {e}")
            return []

    def _merge_by_product(self, products: List[Dict]) -> List[Dict]:
        """按产品名合并,不截断参数"""
        merged: Dict[str, Dict] = {}
        for p in products:
            name = str(p.get("name", "")).strip()
            if not name or name == "∅":
                continue
            tech = p.get("tech_params", "")
            if isinstance(tech, list):
                tech = "；".join(str(t) for t in tech if t)
            elif isinstance(tech, dict):
                tech = "；".join(str(v) for v in tech.values() if v)
            tech = str(tech).strip() if tech else ""
            if not tech:
                continue

            if name in merged:
                existing = merged[name].get("tech_params", "")
                if tech and tech not in existing:
                    merged[name]["tech_params"] = existing + "；" + tech
            else:
                merged[name] = {"name": name, "tech_params": tech}
        return list(merged.values())

    # ==================== P1-7: 覆盖率门禁 ====================

    def _coverage_check(
        self,
        original_rows: List[Dict],
        extracted_products: List[Dict],
    ) -> Dict:
        """P1-7: 用行级 SHA 对比覆盖率,作为质量门禁

        返回: {coverage, matched, missing_shas, status}
        status: 'pass' (>=0.95) / 'warn' (0.85-0.95) / 'fail' (<0.85)
        """
        if not original_rows:
            return {"coverage": 0.0, "matched": 0, "missing_shas": [], "status": "fail"}

        # 原行 SHA: (product_name + tech_params 前 50 字符)
        original_shas = set()
        for r in original_rows:
            key = f"{r['product_name']}|{r['tech_params'][:50]}"
            original_shas.add(hashlib.md5(key.encode("utf-8")).hexdigest())

        # 抽取结果 SHA
        extracted_shas = set()
        for p in extracted_products:
            name = p.get("name", "")
            tech = p.get("tech_params", "")
            if isinstance(tech, list):
                tech = "；".join(str(t) for t in tech if t)
            elif isinstance(tech, dict):
                tech = "；".join(str(v) for v in tech.values() if v)
            tech = str(tech).strip()
            key = f"{name}|{tech[:50]}"
            extracted_shas.add(hashlib.md5(key.encode("utf-8")).hexdigest())

        matched = len(original_shas & extracted_shas)
        coverage = matched / max(len(original_shas), 1)

        if coverage >= 0.95:
            status = "pass"
        elif coverage >= 0.85:
            status = "warn"
        else:
            status = "fail"

        missing = list(original_shas - extracted_shas)[:5]
        logger.info(
            f"  [coverage] 原行={len(original_shas)}, 抽取唯一={len(extracted_shas)}, 命中={matched}, "
            f"coverage={coverage:.1%}, status={status}"
        )
        return {
            "coverage": coverage,
            "matched": matched,
            "missing_shas": missing,
            "status": status,
        }

    def analyze_schema(self, sheet_info: Dict) -> Optional[Dict]:
        """
        Schema 自发现：采样前30行推断结构
        """
        markdown = sheet_info.get("markdown_preview", "")

        # 采样前30行
        lines = [l for l in markdown.split("\n") if l.startswith("|") and not l.startswith("| ---")]
        SAMPLE_SIZE = 30
        sampled_lines = lines[:min(SAMPLE_SIZE + 1, len(lines))]
        sampled_markdown = "\n".join(sampled_lines)

        total_rows = len([l for l in lines if l.startswith("|")]) - 1

        prompt = f"""你是一个数据 Schema 分析专家。请分析以下 Excel 表格的列结构。

【表格信息】
- 总数据量: 约 {total_rows} 行
- 以下展示前 {len(sampled_lines) - 1} 行样本：

{sampled_markdown}

【任务】
请识别产品名称列和技术参数列，输出 JSON 格式：
{{
  "header_row_index": 1,
  "product_name_column": "B或C等列字母",
  "tech_param_columns": ["D或E等列字母"],
  "has_merged_products": true或false,
  "notes": "简短说明"
}}

列字母用 A/B/C... 格式。只输出 JSON。"""

        try:
            response = self._call_llm(prompt, timeout=180)
            if not response:
                return None

            import re
            json_match = re.search(r'\{[\s\S]*\}', response)
            if not json_match:
                return None

            schema = json.loads(json_match.group())
            logger.info(f"  Schema分析完成: {schema.get('product_name_column')}, 参数列{schema.get('tech_param_columns')}")
            return schema

        except Exception as e:
            logger.warning(f"  Schema分析失败: {e}")
            return None

    def extract_products(self, sheet_info: Dict, schema: Dict) -> List[Dict]:
        """第二步：精准抽取 - 改造后走分块并行 + forward-fill 管线

        改造点 (P0-2/P0-3/P0-4/P1-7):
        1. forward-fill 收集所有数据行(共享状态机,所有 fallback 路径都正确处理合并)
        2. 切 30 行/chunk 并发调 LLM(替代原来 1 次大 prompt)
        3. 不再截断 30/40/80 字符
        4. 覆盖率门禁 <85% 自动 fallback 到 legacy 路径
        """
        ws = sheet_info.get("ws")
        if not ws:
            logger.warning("  无worksheet引用，使用旧方法")
            return self._extract_products_legacy(sheet_info, schema)

        # P0-4: 用 forward-fill 收集行(替代内联状态机)
        rows_with_fill = self._collect_rows_with_forward_fill(sheet_info, schema)
        if not rows_with_fill:
            logger.warning("  未收集到任何数据行")
            return []

        # P0-2: 分块并行 LLM 抽取(替代 1 次大 prompt)
        products = self._chunk_extract(rows_with_fill, schema, chunk_size=30, max_workers=4)

        # P1-7: 覆盖率门禁
        coverage = self._coverage_check(rows_with_fill, products)
        if coverage["status"] == "fail":
            logger.warning(
                f"  覆盖率 {coverage['coverage']:.1%} < 85%, 触发 fallback 路径"
            )
            return self._extract_simple_fallback(rows_with_fill)
        elif coverage["status"] == "warn":
            logger.warning(f"  覆盖率 {coverage['coverage']:.1%} 在 85-95% 警戒区")

        return products

    def _extract_by_products(self, products, all_param_rows):
        """根据LLM识别的产品区域提取参数"""
        all_results = []
        for prod in products:
            start_row = prod.get("row", 0)
            end_row = prod.get("end_row", start_row)
            name = prod.get("name", prod.get("product_name", "未知"))

            prod_params = []
            for param in all_param_rows:
                if start_row <= param["row"] <= end_row:
                    tech = param.get("tech_params", "")
                    if tech:
                        prod_params.append(tech)

            if name and name != "未知" and prod_params:
                all_results.append({"name": name, "tech_params": "；".join(prod_params)})

        return all_results

    def _extract_simple(self, all_param_rows, header_rows=None):
        """简化提取：直接收集所有有tech_params的行"""
        results = []

        # 分析数据结构：根据A列的模式判断Excel类型
        # 情况1：A列包含"标的名称："或"产品名称：" -> 投标产品参数表
        # 情况2：A列是空或序号 -> 功能清单类

        # 检查是否包含"标的名称"模式（检查header_rows和all_param_rows）
        def check_product_title(rows):
            for p in rows[:30]:
                a = str(p.get("A", ""))
                if "标的名称" in a or "产品名称" in a:
                    return True
            return False

        has_product_title = check_product_title(header_rows) if header_rows else check_product_title(all_param_rows)

        if has_product_title:
            # 投标产品参数表结构：A列包含"标的名称：XXX"
            # 构建row_to_product映射：从header_rows中找到所有产品标题行
            row_to_product = {}
            for h in header_rows:
                a_val = h.get("A", "")
                if "标的名称：" in a_val or "产品名称：" in a_val:
                    sep = "：" if "：" in a_val else ":"
                    parts = a_val.split(sep)
                    if len(parts) >= 2:
                        row_to_product[h["row"]] = parts[1].strip()

            # 按行号排序，便于找到每个产品标题的下一个标题
            sorted_product_rows = sorted(row_to_product.keys())

            # 为每个产品标题找到其对应的参数行范围
            for idx, prod_row in enumerate(sorted_product_rows):
                product_name = row_to_product[prod_row]
                # 确定此产品的参数行范围：下一个产品标题之前的行
                next_prod_row = sorted_product_rows[idx + 1] if idx + 1 < len(sorted_product_rows) else float('inf')

                # 收集此产品下的所有tech_params
                for param in all_param_rows:
                    param_row = param.get("row", 0)
                    if prod_row < param_row < next_prod_row:
                        tech = param.get("tech_params", "")
                        if tech:
                            results.append({"name": product_name, "tech_params": tech})
        else:
            # 功能清单类结构
            current_module = ""

            for param in all_param_rows:
                name = param.get("module", "")
                func = param.get("func_name", "")
                tech = param.get("tech_params", "")

                if not tech:
                    continue

                # 更新当前模块
                if name:
                    current_module = name

                # 构建产品名称
                if name and func:
                    full_name = f"{name}-{func}"
                elif name:
                    full_name = name
                elif func:
                    full_name = func
                else:
                    full_name = "未命名"

                results.append({"name": full_name, "tech_params": tech})

        return results

    def _is_section_header(self, a_val: str, b_val: str, row_data: list) -> bool:
        """
        判断是否为分组标题行（如"机房部署"、"教室端部署"）
        分组标题行特征：
        - A列是纯中文分组名称（非序号、非空）
        - B列及后续列为空
        - 后续数据行有实际产品内容
        """
        if not a_val or a_val == '∅':
            return False

        # 排除产品标题行（包含"标的名称："或"产品名称："）
        a_str = a_val.strip()
        if "标的名称" in a_str or "产品名称" in a_str:
            return False

        # 排除技术参数段落标题（如"一、基本要求"、"二、功能要求"）
        # 这些是D列内容的延续，不是A列的分组标题
        if "要求" in a_str or "功能" in a_str or "参数" in a_str:
            return False

        # 检查是否是分组标题：中文名称，B列为空
        if b_val and b_val != '∅':
            return False  # B列有内容，可能是产品行

        if not a_str or a_str in ['序号', '∅', 'None']:
            return False

        # 检查A列是否是纯中文分组名称（不含数字序号）
        # 分组标题通常不包含纯数字序号
        is_pure_chinese = all('\u4e00' <= c <= '\u9fff' for c in a_str if c not in '（）()，。、')
        is_numeric_sequence = a_str.isdigit() or a_str.replace('.', '').isdigit()

        if is_numeric_sequence:
            return False  # 这是序号行

        # 分组标题特征：A列是中文且B列为空
        return is_pure_chinese and len(a_str) > 2

    def _is_data_row_by_schema(self, a_val: str, b_val: str, row_data: list, product_col_idx: int = 2, in_标的_section: bool = False) -> bool:
        """
        判断是否为有效数据行（基于Schema配置）
        product_col_idx: 产品名称列的1-based索引（2=B列, 1=A列）
        in_标的_section: 是否处于"标的名称"产品区域内（A列包含"标的名称"的行到下一个"标的名称"行之前）
        """
        a_str = a_val.strip() if a_val else ""

        # 排除表头行（包括"序号"作为A列值，或C列包含"技术参数"等）
        header_keywords = ['设备或材料名称', '产品名称', '品牌', '型号', '规格型号', '技术参数', '数量', '单位', '渠道价', '序号']
        if b_val in header_keywords:
            return False
        if a_str in header_keywords:
            return False
        # C列是"技术参数与性能指标"时是表头行
        c_val = row_data[2].strip() if len(row_data) > 2 else ""
        if c_val == '技术参数与性能指标':
            return False

        # 如果A列包含"标的名称："，这是产品标题行，不是数据行
        if "标的名称" in a_str or "产品名称" in a_str:
            return False

        # 获取产品名称列的值
        if product_col_idx == 1:
            # 产品名在A列
            # 如果A列是纯中文产品名（如"摄像机"、"吊麦"），则是有效数据行
            if a_str and not a_str.isdigit() and len(a_str) > 1:
                is_pure_chinese = all('\u4e00' <= c <= '\u9fff' for c in a_str if c not in '（）()，。、、- ')
                if is_pure_chinese:
                    return True
            # 如果A列是序号（如"1"、"2"）
            if a_str.isdigit() or (a_str.replace('.', '').isdigit() and len(a_str) <= 3):
                return True
            # 如果A列为空但D列有技术参数内容，这也是有效数据行
            # （表示这是当前产品的技术参数延续行）
            d_val = row_data[3].strip() if len(row_data) > 3 else ""
            if in_标的_section and d_val and len(d_val) > 5:
                return True
        else:
            # 产品名在B列（原逻辑）
            if not b_val or b_val == '∅':
                return False
            # A列是序号
            if a_str.isdigit() or (a_str.replace('.', '').isdigit() and len(a_str) <= 3):
                return True
            # B列有内容（设备或材料名称）
            if b_val and b_val != '∅' and len(b_val) > 0:
                return True

        return False

    def _is_data_row(self, a_val: str, b_val: str, row_data: list) -> bool:
        """
        判断是否为有效数据行
        有效数据行特征：
        - A列是序号（数字）或B列有设备名称
        - 至少有某些列有内容
        - B列不能是表头关键词
        """
        # 排除表头行
        header_keywords = ['设备或材料名称', '产品名称', '品牌', '型号', '规格型号', '技术参数', '数量', '单位', '渠道价', '序号']
        if b_val in header_keywords:
            return False

        if not b_val or b_val == '∅':
            return False

        # A列是序号
        a_str = a_val.strip() if a_val else ""
        if a_str.isdigit() or (a_str.replace('.', '').isdigit() and len(a_str) <= 3):
            return True

        # B列有内容（设备或材料名称）
        if b_val and b_val != '∅' and len(b_val) > 0:
            return True

        return False

    def _find_tech_param_column(self, ws, min_row: int, max_row: int, min_col: int, max_col: int) -> int:
        """
        找到技术参数列 - 通过分析内容长度找到包含最长文本的列
        通常技术参数列(I列，索引9)包含最长的详细描述
        """
        col_text_lengths = {}

        for col in range(min_col, max_col + 1):
            total_length = 0
            sample_count = 0
            for row in range(min_row, max_row + 1):
                val = ws.cell(row=row, column=col).value
                if val and isinstance(val, str):
                    text_len = len(val.strip())
                    if text_len > 20:  # 只统计有意义的长度
                        total_length += text_len
                        sample_count += 1

            if sample_count > 0:
                col_text_lengths[col] = total_length / sample_count

        # 找到平均文本长度最长的列
        if col_text_lengths:
            best_col = max(col_text_lengths.items(), key=lambda x: x[1])[0]
            logger.info(f"  列文本长度分析: { {k: f'{v:.1f}' for k, v in col_text_lengths.items()} }")
            logger.info(f"  选择技术参数列: {best_col}")
            return best_col

        return 9  # 默认返回I列(第9列)

    def _extract_simple_fallback(self, all_rows: List[Dict]) -> List[Dict]:
        """简化提取Fallback：直接收集所有有tech_params的行"""
        results = []

        for row_info in all_rows:
            name = row_info.get("product_name", "")
            tech = row_info.get("tech_params", "")

            if not name or name == '∅' or name == 'None':
                continue
            if not tech or tech == '∅' or tech == 'None':
                continue

            # 使用完整产品名（模块+名称）
            module = row_info.get("module", "")
            if module and module not in name:
                full_name = f"{module}-{name}"
            else:
                full_name = name

            results.append({
                "name": full_name.strip(),
                "tech_params": tech.strip()
            })

        return results
    def _extract_products_fallback(self, all_param_rows: List, header_rows: List, schema: Dict) -> List[Dict]:
        """Fallback方法：当LLM结构分析超时时使用简化方法"""
        logger.info("  使用Fallback简化方法提取...")
        return self._extract_simple(all_param_rows, header_rows)

        # 第三步：按产品分段提取参数
        all_results = []
        chunk_size = 20

        # 建立行号到产品名的映射
        row_to_product = {}
        for p in products:
            start = p.get("row", 0)
            end = p.get("end_row", start)
            name = p.get("product_name", "未知")
            for r in range(start, end + 1):
                row_to_product[r] = name

        for prod_idx, prod_info in enumerate(products):
            start_row = prod_info.get("row", 0)
            end_row = prod_info.get("end_row", prod_info.get("end", start_row))
            product_name = prod_info.get("product_name", prod_info.get("name", "未知"))

            # 收集该产品范围内的参数行
            prod_params = []
            for param in all_param_rows:
                if start_row <= param["row"] <= end_row:
                    prod_params.append(param)

            if not prod_params:
                continue

            logger.info(f"  产品'{product_name}': {len(prod_params)}条参数")

            for i in range(0, len(prod_params), chunk_size):
                chunk = prod_params[i:i + chunk_size]
                chunk_num = i // chunk_size + 1
                total_chunks = (len(prod_params) + chunk_size - 1) // chunk_size

                data_str = json.dumps(chunk, ensure_ascii=False, indent=2)
                prompt = f"""你是一位数据解析专家。请从以下数据中提取产品参数。

【产品名称】
{product_name}

【参数数据】
{data_str}

【重要格式要求】
- tech_params必须是字符串类型，不要是对象或嵌套结构
- 如果原始数据是键值对，直接拼接成字符串，如："HDMI输入接口≥2路，HDMI输出接口≥3路"
- 如果原始数据是列表，合并成字符串
- 不要返回 {{"name": "xxx", "value": "yyy"}} 这样的嵌套结构

【输出格式】
[
  {{"name": "{product_name}", "tech_params": "技术参数字符串"}}
]

直接输出JSON数组，不要解释。"""

                try:
                    logger.info(f"    块 {chunk_num}/{total_chunks}")
                    response = self._call_llm(prompt, timeout=300)
                    if response:
                        json_match = re.search(r'\[.*\]', response, re.DOTALL)
                        if json_match:
                            try:
                                chunk_results = json.loads(json_match.group())
                                if isinstance(chunk_results, list):
                                    all_results.extend(chunk_results)
                            except:
                                pass
                except Exception as e:
                    logger.warning(f"    块 {chunk_num} 失败: {e}")

                time.sleep(1)

        # 第四步：合并同一产品的参数
        merged_dict = {}
        for p in all_results:
            name = p.get("name", "")
            if isinstance(name, list):
                name = str(name)
            name = name.strip() if hasattr(name, 'strip') else str(name)
            if not name or name == "∅":
                continue

            tech_params = p.get("tech_params", "")
            if isinstance(tech_params, list):
                tech_params = "；".join(str(t) for t in tech_params if t)
            elif isinstance(tech_params, dict):
                # 如果是dict，提取所有value拼接
                tech_params = "；".join(str(v) for v in tech_params.values() if v)
            if hasattr(tech_params, 'strip'):
                tech_params = tech_params.strip()
            else:
                tech_params = str(tech_params)

            if not tech_params:
                continue

            if name in merged_dict:
                existing = merged_dict[name].get("tech_params", "")
                if tech_params not in existing:
                    merged_dict[name]["tech_params"] = existing + "；" + tech_params
            else:
                merged_dict[name] = {"name": name, "tech_params": tech_params}

        return list(merged_dict.values())

    def _column_letter_to_index(self, col_letter: str) -> int:
        if not col_letter:
            return 1
        col_letter = col_letter.upper().strip()
        result = 0
        for c in col_letter:
            result = result * 26 + (ord(c) - ord('A') + 1)
        return result

    def _extract_products_fallback(self, all_param_rows: List, header_rows: List, schema: Dict) -> List[Dict]:
        """Fallback方法：当LLM结构分析超时或失败时使用启发式方法"""
        logger.info("  使用Fallback启发式方法提取产品...")

        # 根据schema的has_merged_products信息推断产品区域
        # 找到所有A列包含冒号的行作为产品标题行
        product_starts = []
        for h in header_rows:
            a_str = h.get("A", "")
            if "：" in a_str or ":" in a_str:
                sep = "：" if "：" in a_str else ":"
                parts = a_str.split(sep)
                if len(parts) >= 2:
                    product_starts.append({
                        "row": h.get("row", 0),
                        "name": parts[1].strip()
                    })

        product_starts.sort(key=lambda x: x["row"])
        logger.info(f"  找到 {len(product_starts)} 个潜在产品标题行")

        if not product_starts:
            # 如果没有找到冒号行，使用表头行信息推断
            # 每个产品区域对应一个产品标题行+表头行+参数行
            results = []
            current_name = "未识别产品"
            current_params = []

            for param in all_param_rows:
                row_num = param.get("row", 0)
                # 检查是否到了下一个产品区域
                next_product = False
                for ps in product_starts:
                    if ps["row"] == row_num:
                        next_product = True
                        break

                if next_product:
                    # 保存前一个产品的参数
                    if current_params:
                        results.append({
                            "name": current_name,
                            "tech_params": "；".join(current_params)
                        })
                    # 开始新产品
                    for ps in product_starts:
                        if ps["row"] == row_num:
                            current_name = ps["name"]
                            break
                    current_params = []
                    tech_p = param.get("D", "")
                    if tech_p:
                        current_params.append(tech_p)
                else:
                    tech_p = param.get("D", "")
                    if tech_p:
                        current_params.append(tech_p)

            # 保存最后一个产品
            if current_params:
                results.append({
                    "name": current_name,
                    "tech_params": "；".join(current_params)
                })

            return results

        # 使用产品标题行识别结果
        products = []
        for i, ps in enumerate(product_starts):
            start_row = ps["row"]
            end_row = product_starts[i + 1]["row"] - 1 if i + 1 < len(product_starts) else 99999
            products.append({
                "row": start_row,
                "end_row": end_row,
                "name": ps["name"]
            })

        # 收集每个产品的参数
        results = []
        for prod in products:
            prod_params = []
            for param in all_param_rows:
                if prod["row"] <= param["row"] <= prod["end_row"]:
                    tech_p = param.get("D", "")
                    if tech_p:
                        prod_params.append(tech_p)
            if prod_params:
                results.append({
                    "name": prod["name"],
                    "tech_params": "；".join(prod_params)
                })

        logger.info(f"  Fallback提取: {len(results)} 个产品")
        return results

    def _extract_products_legacy(self, sheet_info: Dict, schema: Dict) -> List[Dict]:
        markdown_lines = sheet_info["markdown_preview"].split("\n")
        data_rows = "\n".join([l for l in markdown_lines if not l.startswith("| -")])
        prompt = EXTRACTION_PROMPT.format(schema_analysis=json.dumps(schema, ensure_ascii=False), data_start_row=1, data_rows=data_rows)
        response = self._call_llm(prompt, timeout=300)
        if not response:
            return []
        products = self._extract_json(response)
        return products if isinstance(products, list) else [products]

    def validate_alignment(self, products: List[Dict]) -> Dict:
        """第三步：校验名称-参数对齐"""
        issues = []
        valid_products = []

        for idx, p in enumerate(products):
            name = p.get("name", "").strip()
            params = p.get("tech_params", "")

            if not name or name == "∅" or name == "null":
                issues.append(f"第{idx}条: 产品名称为空")
                continue
            if not params or params == "null":
                issues.append(f"第{idx}条({name}): 技术参数为空")
                continue

            valid_products.append(p)

        return {
            "valid_products": valid_products,
            "issue_count": len(issues),
            "issues": issues,
            "completeness": len(valid_products) / len(products) if products else 0
        }


# ==================== 主解析器 ====================

class TextClient:
    """Excel 产品提取器 - LLM 两步法"""

    def __init__(self, model: str = None, timeout: int = None, max_workers: int = 1, task_id: str = None):
        self.model = model or config.LLM_EXCEL_MODEL
        self.timeout = timeout or config.LLM_EXCEL_TIMEOUT
        self.max_workers = max_workers
        self.task_id = task_id
        self.extractor = QwenExcelExtractor(model=self.model, timeout=self.timeout)

    def parse_excel_file(self, filepath: str, parse_mode: str = "llm", task_id: str = None) -> List[dict]:
        """解析 Excel 文件的主入口 - 处理所有Sheet

        改造后流程 (P0+P1):
        1. ExcelPreprocessor (max_rows=5000, max_cols=256) 读取全部
        2. 对每个 Sheet:
           a. 优先 _auto_detect_structure (零 LLM 调用)
           b. 置信度 < 0.7 才回退到 LLM analyze_schema
           c. _collect_rows_with_forward_fill (P0-4 修合并 bug)
           d. _chunk_extract (P0-2 分块并行 4 路)
           e. _coverage_check (P1-7 覆盖率门禁)
        3. 跨 Sheet 按产品名去重合并
        """
        if task_id:
            self.task_id = task_id

        logger.info("=" * 60)
        logger.info(f"[开始] 解析Excel: {filepath}")
        logger.info(f"  模型: {self.model}")
        logger.info("=" * 60)

        try:
            # 步骤1: 预处理 - Excel 转结构化
            logger.info("  步骤1: Excel读取(5000行×256列)...")
            sheets = self.extractor.preprocessor.load_excel(filepath)
            if not sheets:
                logger.warning("  Excel读取失败")
                return []

            logger.info(f"  共有 {len(sheets)} 个Sheet")

            # 处理所有Sheet，收集所有产品
            all_products = []
            for sheet_info in sheets:
                logger.info(f"  ---")
                logger.info(f"  处理Sheet: {sheet_info['sheet_name']}")
                logger.info(f"    数据维度: {sheet_info['dimensions']}")

                # 步骤2a: P1-5 自动检测表头/列结构(零 LLM)
                logger.info("    步骤2a: 自动表头检测...")
                auto_schema = self.extractor._auto_detect_structure(sheet_info)
                auto_conf = auto_schema.get("confidence", 0.0)

                if auto_conf >= 0.6 and auto_schema.get("product_col_idx") and auto_schema.get("tech_col_idx"):
                    schema = auto_schema
                    logger.info(f"      [auto] confidence={auto_conf:.2f} 足够,跳过 LLM schema 分析")
                else:
                    # 步骤2b: LLM schema 兜底
                    logger.info(f"    步骤2b: LLM schema 分析(auto confidence={auto_conf:.2f} < 0.6)...")
                    llm_schema = self.extractor.analyze_schema(sheet_info)
                    if not llm_schema:
                        logger.warning(f"    Schema分析失败，跳过此Sheet")
                        continue
                    # 把 LLM 返回的相对索引转成绝对索引
                    llm_schema["header_row_abs"] = sheet_info["min_row"] + max(0, llm_schema.get("header_row_index", 1) - 1)
                    llm_schema["product_col_idx"] = self.extractor._column_letter_to_index(
                        llm_schema.get("product_name_column", "B")
                    )
                    llm_schema["tech_col_idx"] = self.extractor._column_letter_to_index(
                        (llm_schema.get("tech_param_columns") or ["D"])[0]
                    )
                    schema = llm_schema

                logger.info(
                    f"      产品列: {schema.get('product_name_column')}, "
                    f"参数列: {schema.get('tech_param_columns')}, "
                    f"merged={schema.get('has_merged_products', False)}"
                )

                # 步骤3+4: 分块并行抽取 + 覆盖率门禁(在 extract_products 内部完成)
                logger.info("    步骤3: 分块并行抽取...")
                products = self.extractor.extract_products(sheet_info, schema)
                logger.info(f"      提取到 {len(products)} 个产品")

                # 步骤5: 校验对齐
                logger.info("    步骤5: 校验对齐...")
                validation = self.extractor.validate_alignment(products)
                valid = validation["valid_products"]
                logger.info(f"      校验通过: {len(valid)} 个, completeness={validation.get('completeness', 0):.1%}")

                # 为每个产品添加Sheet来源标记
                for p in valid:
                    p["_source_sheet"] = sheet_info["sheet_name"]

                all_products.extend(valid)

            # 去重：按产品名合并
            merged_dict = {}
            for p in all_products:
                name = p.get("name", "").strip()
                if not name:
                    continue
                tech_params = p.get("tech_params", "")
                if name in merged_dict:
                    existing = merged_dict[name].get("tech_params", "")
                    if tech_params and tech_params not in existing:
                        merged_dict[name]["tech_params"] = existing + "；" + tech_params
                else:
                    merged_dict[name] = p

            final_products = list(merged_dict.values())

            logger.info("=" * 60)
            logger.info(f"[完成] 最终产出 {len(final_products)} 个产品")
            logger.info("=" * 60)
            for i, item in enumerate(final_products[:10], 1):
                name = item.get("name", "")[:50]
                params = item.get("tech_params", "")[:50]
                source = item.get("_source_sheet", "")[:20]
                logger.info(f"  [{i}] {name} | {params}... (来源: {source})")
            if len(final_products) > 10:
                logger.info(f"  ... 还有 {len(final_products) - 10} 个产品")
            logger.info("=" * 60)

            return final_products

        except Exception as e:
            logger.error(f"[错误] 解析失败: {e}", exc_info=True)
            raise

    def _select_best_sheet(self, sheets: List[Dict]) -> Dict:
        """选择包含产品信息的最佳 Sheet"""
        if len(sheets) == 1:
            return sheets[0]

        # 优先选择有较多列的 Sheet（更可能包含完整信息）
        best_sheet = sheets[0]
        best_score = 0

        for sheet in sheets:
            markdown = sheet.get("markdown_preview", "")
            score = markdown.count("|")
            if score > best_score:
                best_score = score
                best_sheet = sheet

        logger.info(f"  多Sheet选择: {best_sheet['sheet_name']} (score={best_score})")
        return best_sheet