"""
Excel 解析器 (win32 COM 方式)
"""
import os
import sys
import shutil
from typing import List, Optional, Dict, Any, Tuple
from pathlib import Path

# ============================================================================
# COM 缓存清理 - 解决 pywin32 gen_py 缓存损坏问题
# ============================================================================
def _cleanup_win32com_cache():
    """
    清理 win32com COM 缓存，防止缓存损坏导致的问题。
    """
    if sys.platform != "win32":
        return

    try:
        # 方法1: 使用 win32api.GetSystemDirectory() 找到 gen_py
        try:
            import win32api
            system_dir = Path(win32api.GetSystemDirectory())
            gen_py_path = system_dir.parent / "Python" / "Win32" / "gen_py"
            if gen_py_path.exists():
                shutil.rmtree(gen_py_path, ignore_errors=True)
                print(f"[win32com] Removed gen_py cache: {gen_py_path}")
        except ImportError:
            pass

        # 方法2: 尝试从 win32com.__gen_cache__ 获取
        try:
            import win32com
            gen_py_path = Path(win32com.__gen_cache__)
            if gen_py_path.exists():
                shutil.rmtree(gen_py_path, ignore_errors=True)
                print(f"[win32com] Removed gen_py cache: {gen_py_path}")
        except Exception:
            pass
    except Exception as e:
        print(f"[win32com] Cache cleanup warning: {e}")

from backend.models.customer_requirement import CustomerRequirement
from backend.models.product import Product
from backend.utils.logger import setup_logger

logger = setup_logger("excel_parser")


class ExcelParser:
    """Excel 解析器（仅支持 win32 COM）"""

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("Excel 解析仅支持 Windows 系统")

        # 使用前清理 gen_py 缓存（在导入 win32com.client 之前）
        try:
            gen_py = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Temp', 'gen_py')
            if os.path.exists(gen_py):
                shutil.rmtree(gen_py, ignore_errors=True)
                print(f"[win32com] Cache cleared: {gen_py}")
        except Exception:
            pass

    def _check_com_available(self) -> bool:
        """检查 win32com 是否可用"""
        try:
            import win32com.client
            return True
        except ImportError:
            raise RuntimeError("pywin32 未安装，请运行: pip install pywin32")

    def parse_company_product(self, filepath: str) -> List[Product]:
        """
        解析公司产品 Excel 文件

        Args:
            filepath: Excel 文件路径

        Returns:
            产品列表
        """
        self._check_com_available()
        return self._parse_products_with_com(filepath)

    def parse_customer_requirement(self, filepath: str) -> List[CustomerRequirement]:
        """
        解析客户需求 Excel 文件

        Args:
            filepath: Excel 文件路径

        Returns:
            客户需求列表
        """
        self._check_com_available()
        return self._parse_customer_with_com(filepath)

    def _parse_products_with_com(self, filepath: str) -> List[Product]:
        """使用 win32 COM 解析公司产品

        P1-3 改造：先提取结构化 layout（merge map + column map），
        然后基于结构化数据进行 forward-fill 和水平合并处理
        """
        import win32com.client

        products = []
        excel = None
        wb = None

        try:
            excel = win32com.client.Dispatch("Excel.Application")
            wb = excel.Workbooks.Open(os.path.abspath(filepath))

            sheet_count = wb.Worksheets.Count
            for i in range(1, sheet_count + 1):
                sheet = wb.Worksheets(i)
                used_range = sheet.UsedRange
                if not used_range:
                    continue

                # P1-3: 先提取结构化 layout（merge map + column map）
                layout = self._extract_structured_layout(sheet, used_range)
                if layout is None:
                    continue

                # 解析所有产品行（基于结构化 layout）
                products.extend(self._parse_product_rows(sheet, layout, used_range))

            logger.info(f"产品解析完成: {len(products)} 个产品")
            # 打印每个产品的详细信息
            for idx, prod in enumerate(products, 1):
                brand_model = f"{prod.brand or ''} {prod.model or ''}".strip()
                price_info = f", 渠道价: {prod.channel_price}" if prod.channel_price else ""
                logger.info(f"  [{idx}] {prod.name}{f' ({brand_model})' if brand_model else ''}{price_info}")
                if prod.tech_params:
                    tech_summary = prod.tech_params[:150] + "..." if len(prod.tech_params) > 150 else prod.tech_params
                    logger.info(f"      技术参数: {tech_summary.replace(chr(10), ' ')}")
            return products

        finally:
            try:
                if wb:
                    wb.Close(False)
            except Exception:
                pass
            try:
                if excel:
                    excel.Quit()
            except Exception:
                pass

    def _extract_structured_layout(self, sheet, used_range) -> Optional[dict]:
        """P1-3: 提取结构化 layout（替代硬编码 A-F 列）

        Returns:
            {
                "header_row": int,
                "col_map": {"序号": idx, "产品分类": idx, ...},
                "merge_map": {
                    "vertical": [(min_row, max_row, min_col, max_col), ...],
                    "horizontal": [(min_row, max_row, min_col, max_col), ...],
                    "value_map": {(row, col): value, ...}  # 合并区域的 anchor 值
                },
                "section_boundaries": [(start_row, end_row, section_name), ...]
            }
        """
        # 1. 找表头行
        header_row = self._find_product_header_row(sheet, used_range)
        if header_row < 0:
            return None

        # 2. 动态建立列映射（不再硬编码 A-F）
        col_map = self._build_dynamic_column_map(sheet, header_row, used_range)

        # 3. 提取合并单元格信息
        merge_map = self._extract_merge_map(sheet, used_range)

        # 4. 识别段边界（一级模块标题）
        section_boundaries = self._extract_section_boundaries(sheet, header_row, used_range)

        logger.info(
            f"  [com-layout] 表头行={header_row}, "
            f"列映射={list(col_map.keys())}, "
            f"垂直合并={len(merge_map['vertical'])}, "
            f"水平合并={len(merge_map['horizontal'])}, "
            f"段数={len(section_boundaries)}"
        )

        return {
            "header_row": header_row,
            "col_map": col_map,
            "merge_map": merge_map,
            "section_boundaries": section_boundaries,
        }

    def _build_dynamic_column_map(self, sheet, header_row: int, used_range) -> dict:
        """动态识别列映射（基于表头关键词匹配，不再硬编码 A-F）

        支持的列类型：
        - 序号 (Sequence)
        - 产品分类 (Category)
        - 产品名称 (Product Name)
        - 品牌 (Brand)
        - 型号 (Model)
        - 技术参数 (Tech Params)
        - 渠道价 (Channel Price)
        """
        # 列定义：关键词白名单（按优先级）
        column_definitions = [
            ("序号", ["序号", "编号", "No.", "NO.", "ID", "#"]),
            ("产品分类", ["产品分类", "分类", "一级分类", "模块", "系统名称"]),
            ("产品名称", ["产品名称", "名称", "设备名称", "标的名称", "货物名称"]),
            ("品牌", ["品牌", "Brand"]),
            ("型号", ["型号", "Model", "规格型号"]),
            ("技术参数", ["技术参数", "参数", "规格", "技术要求", "技术指标", "配置", "说明"]),
            ("渠道价", ["渠道价", "市场价", "单价", "价格", "Price"]),
            ("单位", ["单位", "Unit"]),
            ("数量", ["数量", "Qty", "Quantity"]),
        ]

        # 读取表头行所有列的值
        col_map = {}
        max_col_to_scan = min(used_range.Column + used_range.Columns.Count, 20)
        header_values = []
        for col in range(1, max_col_to_scan + 1):
            val = str(sheet.Cells(header_row, col).Value or "").strip()
            header_values.append((col, val))

        # 关键词匹配（首次出现的列）
        used_cols = set()
        for col_name, keywords in column_definitions:
            for col, val in header_values:
                if col in used_cols:
                    continue
                if any(kw in val for kw in keywords):
                    col_map[col_name] = col - 1  # 转为 0-based
                    used_cols.add(col)
                    break

        # 兜底：未识别的列按位置硬编码（保留向后兼容）
        fallback = {
            "序号": 0, "产品分类": 1, "产品名称": 2,
            "品牌": 3, "型号": 4, "技术参数": 5, "渠道价": 4,
        }
        for k, v in fallback.items():
            if k not in col_map:
                col_map[k] = v

        return col_map

    def _extract_merge_map(self, sheet, used_range) -> dict:
        """提取合并单元格信息（垂直 + 水平）

        Returns:
            {
                "vertical": [(min_row, max_row, min_col, max_col), ...],
                "horizontal": [(min_row, max_row, min_col, max_col), ...],
                "value_map": {(row, col): value, ...}  # 合并区域填充值
            }
        """
        vertical = []
        horizontal = []
        value_map = {}

        try:
            # win32 COM 获取合并单元格（通过遍历 MergedCells）
            for mr in sheet.UsedRange.MergeCells:
                # mr 是 MergedCell 区域
                min_row = mr.Row
                max_row = min_row + mr.Rows.Count - 1
                min_col = mr.Column
                max_col = min_col + mr.Columns.Count - 1

                # 获取 anchor 值（合并区域的左上角值）
                anchor_value = str(mr.Cells(1, 1).Value or "").strip()

                if max_row > min_row and max_col > min_row:
                    # 二维合并（罕见），同时记录
                    vertical.append((min_row, max_row, min_col, max_col))
                    horizontal.append((min_row, max_row, min_col, max_col))
                elif max_row > min_row:
                    vertical.append((min_row, max_row, min_col, max_col))
                elif max_col > min_col:
                    horizontal.append((min_row, max_row, min_col, max_col))

                # 填充 value_map：合并区域所有单元格都映射到 anchor 值
                if anchor_value:
                    for r in range(min_row, max_row + 1):
                        for c in range(min_col, max_col + 1):
                            value_map[(r, c)] = anchor_value

        except Exception as e:
            logger.debug(f"  [com-merge] 合并单元格提取失败: {e}")

        return {
            "vertical": vertical,
            "horizontal": horizontal,
            "value_map": value_map,
        }

    def _extract_section_boundaries(self, sheet, header_row: int, used_range) -> list:
        """识别段边界（一级模块标题行）

        Returns:
            [(start_row, end_row, section_name), ...]
        """
        sections = []
        max_row = used_range.Row + used_range.Rows.Count - 1
        current_section = ("", header_row + 1)

        for row in range(header_row + 1, max_row + 1):
            # 只检查 A 列（中文段标题通常在 A 列）
            a_val = str(sheet.Cells(row, 1).Value or "").strip()

            # 检测段标题：A 列非空 + 中文为主 + 不像序号
            if a_val and len(a_val) > 2:
                is_chinese = sum(1 for c in a_val if '\u4e00' <= c <= '\u9fff') > len(a_val) * 0.5
                is_numeric = a_val.replace('.', '').isdigit()
                is_pure_seq = all(c in '一二三四五六七八九十、 （）()' for c in a_val)

                if is_chinese and not is_numeric and not is_pure_seq:
                    # 关闭上一个段
                    if current_section[0]:
                        sections.append((current_section[1], row - 1, current_section[0]))
                    current_section = (a_val, row)

        # 关闭最后一个段
        if current_section[0]:
            sections.append((current_section[1], max_row, current_section[0]))

        return sections

    def _find_product_header_row(self, sheet, used_range) -> int:
        """查找产品表头行"""
        # 查找包含"序号"、"产品名称"等关键词的行
        keywords = ["序号", "产品", "名称", "品牌", "型号", "技术参数"]
        for row in range(1, min(15, used_range.Row + used_range.Rows.Count)):
            cell_values = [str(sheet.Cells(row, col).Value or "") for col in range(1, 10)]
            cell_str = "".join(cell_values)
            if any(kw in cell_str for kw in keywords):
                # 确认是表头行
                if "序号" in cell_str or "产品" in cell_str:
                    return row
        return -1

    def _parse_product_rows(self, sheet, layout: dict, used_range) -> List[Product]:
        """解析产品数据行（P1-3: 基于结构化 layout）

        Args:
            sheet: COM Worksheet 对象
            layout: _extract_structured_layout 返回的结构化数据
            used_range: COM UsedRange 对象
        """
        products = []

        # 从 layout 提取数据（替代硬编码 A-F）
        col_map = layout["col_map"]
        merge_map = layout["merge_map"]
        value_map = merge_map["value_map"]
        header_row = layout["header_row"]

        # 获取主分类名称（从表头附近的单元格）
        main_category = ""
        for row in range(max(1, header_row - 2), header_row):
            val = str(sheet.Cells(row, 1).Value or "")
            if "智慧" in val or "AI" in val or "系统" in val:
                main_category = val
                break

        # 解析数据行
        max_row = used_range.Row + used_range.Rows.Count - 1
        for row in range(header_row + 1, max_row + 1):
            row_data = self._get_row_values_with_merge(sheet, row, 10, value_map)
            if not any(v and v != 'None' for v in row_data):
                continue

            # 序号列（用于判断是否为主分类入口）
            seq_no = str(row_data[col_map.get("序号", 0)] or "").strip()
            if seq_no == 'None':
                seq_no = ""

            # 产品分类（动态映射）
            category_idx = col_map.get("产品分类", 1)
            category_name = str(row_data[category_idx] if category_idx < len(row_data) else "" or "").strip()
            if category_name == 'None':
                category_name = ""

            # 产品名称（动态映射）
            prod_idx = col_map.get("产品名称", 2)
            product_name_c = str(row_data[prod_idx] if prod_idx < len(row_data) else "" or "").strip()
            if product_name_c == 'None':
                product_name_c = ""

            # 确定产品名称：
            # - 如果有序号：
            #   - 列C有值 → 列C是产品名，更新主分类为列B
            #   - 列C为空 → 列B是独立产品名，清空主分类（因为这是新的独立产品线）
            # - 如果没有序号，列C是子模块名，继承上一个主分类
            if seq_no and seq_no != '':
                if product_name_c:
                    # 有子模块的产品（如智慧巡课系统-基础巡课系统）
                    main_category = category_name
                    product_name = product_name_c
                else:
                    # 独立产品（如手机巡课督导系统、平台硬件等）
                    if category_name:
                        product_name = category_name
                        main_category = ""  # 清空主分类
                    else:
                        continue
            elif product_name_c:
                # 子模块行（没有序号），使用列C作为产品名，继承主分类
                product_name = product_name_c
            else:
                continue

            if not product_name or product_name == 'None':
                continue

            # 品牌
            brand_idx = col_map.get("品牌", 3)
            brand = str(row_data[brand_idx] if brand_idx < len(row_data) else "" or "").strip()
            if brand == 'None':
                brand = ""

            # 型号
            model_idx = col_map.get("型号", 4)
            model = str(row_data[model_idx] if model_idx < len(row_data) else "" or "").strip()
            if model == 'None':
                model = ""

            # 技术参数（动态映射 + 处理合并区域）
            tech_idx = col_map.get("技术参数", 5)
            tech_params = self._get_cell_value_with_merge(sheet, row, tech_idx + 1, value_map, max_col=10)
            if tech_params == 'None':
                tech_params = ""

            # 渠道价
            channel_price = None
            price_idx = col_map.get("渠道价", 4)
            if price_idx < len(row_data):
                price_val = row_data[price_idx]
                if price_val and str(price_val).replace('.', '').replace('-', '').isdigit():
                    try:
                        channel_price = float(price_val)
                    except:
                        pass

            # 创建产品（使用完整名称：主分类+子模块名）
            full_name = product_name
            if main_category and main_category not in product_name:
                full_name = f"{main_category}-{product_name}"

            product = Product(
                name=full_name,
                brand=brand if brand else None,
                model=model if model else None,
                tech_params=tech_params,
                channel_price=channel_price,
            )
            products.append(product)

        return products

    def _get_row_values(self, sheet, row: int, max_col: int) -> List:
        """获取行数据（保留兼容，P1-3 后推荐使用 _get_row_values_with_merge）"""
        return [sheet.Cells(row, col).Value for col in range(1, max_col + 1)]

    def _get_row_values_with_merge(
        self,
        sheet,
        row: int,
        max_col: int,
        value_map: dict,
    ) -> List:
        """P1-3: 获取行数据，自动展开合并单元格的值

        Args:
            value_map: {(row, col): value} 来自 _extract_merge_map
        """
        result = []
        for col in range(1, max_col + 1):
            # 优先使用合并区域填充值
            if (row, col) in value_map:
                result.append(value_map[(row, col)])
            else:
                result.append(sheet.Cells(row, col).Value)
        return result

    def _get_cell_value_with_merge(
        self,
        sheet,
        row: int,
        col_1based: int,
        value_map: dict,
        max_col: int = 10,
    ) -> str:
        """P1-3: 获取单元格值，自动展开合并区域

        与 _get_row_values_with_merge 类似，但返回字符串
        """
        # 优先使用 value_map
        if (row, col_1based) in value_map:
            v = value_map[(row, col_1based)]
            return str(v).strip() if v else ""

        try:
            v = sheet.Cells(row, col_1based).Value
            return str(v).strip() if v is not None else ""
        except Exception:
            return ""

    def _parse_customer_with_com(self, filepath: str) -> List[CustomerRequirement]:
        """使用 win32 COM 解析客户需求"""
        import win32com.client

        requirements = []
        excel = None
        wb = None

        try:
            excel = win32com.client.Dispatch("Excel.Application")
            wb = excel.Workbooks.Open(os.path.abspath(filepath))

            sheet_count = wb.Worksheets.Count
            for i in range(1, sheet_count + 1):
                sheet = wb.Worksheets(i)
                used_range = sheet.UsedRange
                if not used_range:
                    continue

                logger.debug(f"处理工作表: {sheet.Name}, 范围: {used_range.Rows.Count} 行 x {used_range.Columns.Count} 列")

                # 步骤1：扫描所有产品类别及其行范围
                products_info = []  # [(name, start_row, end_row), ...]
                current_name = ""
                current_start = -1
                max_row = used_range.Row + used_range.Rows.Count - 1

                for row in range(1, max_row + 1):
                    first_val = sheet.Cells(row, 1).Value
                    first_col = str(first_val) if first_val else ""

                    # 检测产品名称行（包含"标的名称"或"产品名称"等关键词）
                    if "标的名称" in first_col or ("技术要求名称" in first_col and "产品" in first_col):
                        # 保存上一个产品
                        if current_name and current_start > 0:
                            products_info.append((current_name, current_start, row - 1))
                        # 开始新产品
                        current_name = first_col.replace("标的名称：", "").replace("标的名称:", "").strip()
                        if not current_name:
                            current_name = f"产品{row}"
                        current_start = row
                        logger.debug(f"发现产品: {current_name} at row {row}")

                # 保存最后一个产品
                if current_name and current_start > 0:
                    products_info.append((current_name, current_start, max_row))

                logger.info(f"扫描到 {len(products_info)} 个产品")

                # 步骤2：对每个产品，收集其技术参数
                for prod_name, start_row, end_row in products_info:
                    tech_params_parts = []
                    logger.debug(f"处理产品: {prod_name}, 行范围: {start_row}-{end_row}")

                    for row in range(start_row + 1, end_row + 1):
                        row_data = self._get_row_values(sheet, row, used_range.Columns.Count)
                        if not any(v for v in row_data if v):
                            continue

                        # 跳过完全为数字的序号行
                        first_col = str(row_data[0] or "").strip()
                        if first_col and first_col.replace(".", "").isdigit():
                            continue
                        # 跳过列标题行
                        if "技术参数" in first_col or "技术要求" in first_col:
                            continue

                        # 收集所有非空的单元格数据
                        row_texts = []
                        for col_idx, cell_val in enumerate(row_data):
                            if cell_val and str(cell_val).strip():
                                cell_str = str(cell_val).strip()
                                # 跳过明显的列标题
                                if cell_str not in ["序号", "符号标识", "技术要求名称", "技术参数与性能指标", "评分", "None", "nan"]:
                                    row_texts.append(f"[{col_idx+1}]{cell_str}")

                        if row_texts:
                            tech_params_parts.append("; ".join(row_texts))

                    # 合并技术参数并创建需求
                    if tech_params_parts:
                        combined_tech = "\n".join(tech_params_parts).strip()
                        if combined_tech:
                            requirements.append(CustomerRequirement(name=prod_name, tech_params=combined_tech))
                            logger.debug(f"  添加需求: {prod_name}, 参数长度: {len(combined_tech)}")

            logger.info(f"客户需求解析完成: {len(requirements)} 条")
            # 打印每条需求的详细信息
            for idx, req in enumerate(requirements, 1):
                # 截取技术参数的前200字符作为摘要
                tech_summary = req.tech_params[:200] + "..." if len(req.tech_params) > 200 else req.tech_params
                logger.info(f"  [{idx}] {req.name}")
                if tech_summary:
                    logger.info(f"      技术参数: {tech_summary.replace(chr(10), ' ')}")
            return requirements

        finally:
            try:
                if wb:
                    wb.Close(False)
            except Exception:
                pass
            try:
                if excel:
                    excel.Quit()
            except Exception:
                pass

    def parse_text(self, text: str, product_name: str = None) -> List[CustomerRequirement]:
        """解析文本输入"""
        return [
            CustomerRequirement(
                name=product_name or "文本输入产品",
                tech_params=text,
            )
        ]


# 便捷函数
def parse_company_product(filepath: str) -> List[Product]:
    parser = ExcelParser()
    return parser.parse_company_product(filepath)


def parse_customer_requirement(filepath: str) -> List[CustomerRequirement]:
    parser = ExcelParser()
    return parser.parse_customer_requirement(filepath)
