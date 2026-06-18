"""
报告生成服务
"""
import os
from typing import List, Dict
from datetime import datetime
from pathlib import Path

from backend.models.matching import MatchingResult
from backend.utils.logger import setup_logger

logger = setup_logger("service.report")

try:
    import pandas as pd
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    HAS_EXCEL_LIBS = True
except ImportError:
    HAS_EXCEL_LIBS = False


class ReportService:
    """报告生成服务"""

    def __init__(self, output_dir: str = "data/reports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_excel_report(
        self,
        results: List[MatchingResult],
        filename: str = None,
    ) -> str:
        """
        生成 Excel 匹配报告

        Args:
            results: 匹配结果列表
            filename: 输出文件名（不含路径）

        Returns:
            生成的报告文件路径
        """
        if not HAS_EXCEL_LIBS:
            logger.error("pandas 或 openpyxl 未安装")
            raise ImportError("需要安装 pandas 和 openpyxl 库")

        if not filename:
            filename = f"匹配报告_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

        output_path = self.output_dir / filename

        # 创建工作簿
        wb = Workbook()
        ws = wb.active
        ws.title = "匹配结果"

        # 表头
        headers = [
            "客户产品名称",
            "客户技术参数",
            "公司产品名称",
            "型号",
            "品牌",
            "技术参数",
            "匹配度",
            "匹配等级",
            "匹配依据",
        ]

        # 样式
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="4472C4")
        header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

        # 数据行
        for row_idx, result in enumerate(results, 2):
            ws.cell(row=row_idx, column=1, value=result.customer_product_name)
            ws.cell(row=row_idx, column=2, value=result.customer_tech_params)
            ws.cell(row=row_idx, column=3, value=result.matched_product_name)
            ws.cell(row=row_idx, column=4, value=result.matched_model or "")
            ws.cell(row=row_idx, column=5, value=result.matched_brand or "")
            ws.cell(row=row_idx, column=6, value=result.matched_tech_params)
            ws.cell(row=row_idx, column=7, value=f"{result.match_score:.1f}%")
            ws.cell(row=row_idx, column=8, value=self._grade_to_text(result.match_grade))
            ws.cell(row=row_idx, column=9, value=result.match_basis)

            # 匹配度颜色
            score_cell = ws.cell(row=row_idx, column=7)
            if result.match_grade == "high":
                score_cell.fill = PatternFill("solid", fgColor="C6EFCE")  # 绿色
            elif result.match_grade == "medium":
                score_cell.fill = PatternFill("solid", fgColor="FFEB9C")  # 黄色
            else:
                score_cell.fill = PatternFill("solid", fgColor="FFC7CE")  # 红色

            # 边框
            for col in range(1, 10):
                ws.cell(row=row_idx, column=col).border = thin_border
                ws.cell(row=row_idx, column=col).alignment = Alignment(wrap_text=True)

        # 列宽自适应
        column_widths = [20, 40, 20, 15, 10, 40, 10, 10, 50]
        for i, width in enumerate(column_widths, 1):
            ws.column_dimensions[chr(64 + i) if i <= 26 else "A" + chr(64 + i - 26)].width = width

        wb.save(output_path)
        logger.info(f"报告已生成: {output_path}")

        return str(output_path)

    def _grade_to_text(self, grade: str) -> str:
        """等级转文本"""
        mapping = {
            "high": "高质量匹配",
            "medium": "中等匹配",
            "low": "低质量匹配",
        }
        return mapping.get(grade, grade)

    def list_reports(self) -> List[Dict[str, str]]:
        """列出所有报告"""
        reports = []
        for f in self.output_dir.glob("*.xlsx"):
            stat = f.stat()
            reports.append({
                "name": f.name,
                "size": f"{stat.st_size / 1024:.1f} KB",
                "created": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
        return sorted(reports, key=lambda x: x["created"], reverse=True)
