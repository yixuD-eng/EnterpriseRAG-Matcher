"""
匹配结果解释器
生成结构化匹配解释
"""
import re
from typing import List, Dict, Any, Optional, Literal
import httpx

from backend.config import config
from backend.models.explainability import (
    ExplanationResult,
    MatchPoint,
    DifferencePoint,
    ParameterComparison,
    MatchPointType,
)
from backend.utils.logger import setup_logger

logger = setup_logger("core.explainer")

OLLAMA_API_URL = "http://localhost:11434/api/generate"


class MatchExplainer:
    """匹配结果解释器"""

    def __init__(self, llm_model_size: Literal["1.5B", "3B", "7B"] = "1.5B"):
        self.llm_model_size = llm_model_size
        self._model_name = f"qwen2.5:{llm_model_size.lower()}"

    def explain(
        self,
        customer_req_text: str,
        product_desc_text: str,
        match_score: Optional[float] = None,
        match_grade: Optional[str] = None,
    ) -> ExplanationResult:
        """
        生成结构化匹配解释

        Args:
            customer_req_text: 客户需求文本
            product_desc_text: 产品描述文本
            match_score: 匹配分数（可选）
            match_grade: 匹配等级（可选）

        Returns:
            ExplanationResult: 结构化解释结果
        """
        # Step 1: 提取关键词匹配点
        matched_points = self._extract_match_points(customer_req_text, product_desc_text)

        # Step 2: 提取差异点
        difference_points = self._extract_difference_points(customer_req_text, product_desc_text)

        # Step 3: 参数对比
        parameter_comparisons = self._extract_parameter_comparisons(customer_req_text, product_desc_text)

        # Step 4: 生成推理链
        reasoning_chain = self._generate_reasoning_chain(
            customer_req_text,
            product_desc_text,
            matched_points,
            difference_points,
        )

        # Step 5: 生成总结
        summary = self._generate_summary(match_score, match_grade, matched_points, difference_points)

        # Step 6: 计算置信度
        confidence = self._calculate_confidence(
            matched_points,
            difference_points,
            len(reasoning_chain),
        )

        # Step 7: 获取 LLM 增强解释（可选）
        try:
            llm_explanation = self._get_llm_explanation(
                customer_req_text,
                product_desc_text,
                match_score,
            )
            if llm_explanation:
                # 合并 LLM 解释到现有结果
                if llm_explanation.get("summary"):
                    summary = llm_explanation["summary"]
                if llm_explanation.get("reasoning_chain"):
                    reasoning_chain.extend(llm_explanation["reasoning_chain"])
        except Exception as e:
            logger.warning(f"LLM 增强解释失败: {e}")

        return ExplanationResult(
            match_score=match_score or 0.0,
            confidence=confidence,
            summary=summary,
            matched_points=matched_points,
            difference_points=difference_points,
            parameter_comparisons=parameter_comparisons,
            reasoning_chain=reasoning_chain,
        )

    def _extract_match_points(self, customer_text: str, product_text: str) -> List[MatchPoint]:
        """提取匹配点"""
        match_points = []

        # 提取关键词
        customer_keywords = self._extract_keywords(customer_text)
        product_keywords = self._extract_keywords(product_text)

        # 精确匹配
        exact_matches = customer_keywords & product_keywords
        for kw in exact_matches:
            match_points.append(MatchPoint(
                point_type="exact",
                description=f"关键词完全匹配",
                customer_value=kw,
                product_value=kw,
                relevance_score=95.0,
            ))

        # 语义相似匹配
        semantic_matches = self._find_semantic_matches(customer_keywords, product_keywords)
        for kw, score in semantic_matches.items():
            match_points.append(MatchPoint(
                point_type="semantic",
                description=f"语义相关匹配",
                customer_value=kw,
                product_value=kw,
                relevance_score=score,
            ))

        # 推断匹配
        inferred = self._find_inferred_matches(customer_text, product_text, customer_keywords, product_keywords)
        for desc, (customer_val, product_val, score) in inferred.items():
            match_points.append(MatchPoint(
                point_type="inferred",
                description=desc,
                customer_value=customer_val,
                product_value=product_val,
                relevance_score=score,
            ))

        return match_points

    def _extract_difference_points(self, customer_text: str, product_text: str) -> List[DifferencePoint]:
        """提取差异点"""
        difference_points = []

        # 提取关键参数
        customer_params = self._extract_parameters(customer_text)
        product_params = self._extract_parameters(product_text)

        for param_name, customer_val in customer_params.items():
            product_val = product_params.get(param_name)

            if product_val is None:
                # 产品缺少该参数
                difference_points.append(DifferencePoint(
                    aspect=param_name,
                    customer_requirement=str(customer_val),
                    product_capability="未提供该参数",
                    severity=self._assess_severity(param_name, customer_val),
                ))
            elif not self._values_match(param_name, customer_val, product_val):
                # 值不匹配
                severity = self._assess_severity(param_name, customer_val)
                difference_points.append(DifferencePoint(
                    aspect=param_name,
                    customer_requirement=str(customer_val),
                    product_capability=str(product_val),
                    severity=severity,
                ))

        return difference_points

    def _extract_parameter_comparisons(self, customer_text: str, product_text: str) -> List[ParameterComparison]:
        """提取参数对比"""
        comparisons = []

        customer_params = self._extract_parameters(customer_text)
        product_params = self._extract_parameters(product_text)

        all_params = set(customer_params.keys()) | set(product_params.keys())

        for param in all_params:
            customer_val = customer_params.get(param, "未提供")
            product_val = product_params.get(param, "未提供")

            if customer_val == product_val:
                status = "exact"
            elif self._values_match(param, customer_val, product_val):
                status = "similar"
            elif customer_val == "未提供":
                status = "exceeded"
            elif product_val == "未提供":
                status = "missing"
            else:
                status = "similar"

            comparisons.append(ParameterComparison(
                parameter_name=param,
                customer_value=str(customer_val),
                product_value=str(product_val),
                match_status=status,
            ))

        return comparisons

    def _generate_reasoning_chain(
        self,
        customer_text: str,
        product_text: str,
        matched_points: List[MatchPoint],
        difference_points: List[DifferencePoint],
    ) -> List[str]:
        """生成推理链"""
        reasoning = []

        # 基础推理
        if matched_points:
            exact_count = len([p for p in matched_points if p.point_type == "exact"])
            semantic_count = len([p for p in matched_points if p.point_type == "semantic"])
            reasoning.append(f"发现 {exact_count} 个精确匹配项，{semantic_count} 个语义相关项")

        if difference_points:
            critical_count = len([d for d in difference_points if d.severity == "critical"])
            if critical_count > 0:
                reasoning.append(f"存在 {critical_count} 个关键差异需要关注")
            else:
                reasoning.append(f"存在 {len(difference_points)} 个次要差异")

        # 关键词分析
        customer_keywords = self._extract_keywords(customer_text)
        product_keywords = self._extract_keywords(product_text)
        overlap = len(customer_keywords & product_keywords)
        if overlap > 0:
            reasoning.append(f"关键词重叠度: {overlap}/{len(customer_keywords)}")
        else:
            reasoning.append("关键词重叠度较低")

        return reasoning

    def _generate_summary(
        self,
        match_score: Optional[float],
        match_grade: Optional[str],
        matched_points: List[MatchPoint],
        difference_points: List[DifferencePoint],
    ) -> str:
        """生成一句话总结"""
        score = match_score or 0
        grade = match_grade or ("high" if score >= 70 else "medium" if score >= 40 else "low")

        if grade == "high":
            base = "匹配度高"
        elif grade == "medium":
            base = "匹配度中等"
        else:
            base = "匹配度低"

        if matched_points:
            best_match = max(matched_points, key=lambda p: p.relevance_score)
            return f"{base}，主要匹配点: {best_match.description} ({best_match.point_type})"
        elif difference_points:
            worst_diff = max(difference_points, key=lambda d: {"critical": 3, "major": 2, "minor": 1}[d.severity])
            return f"{base}，主要差异: {worst_diff.aspect}"
        else:
            return f"{base}，无法确定具体匹配点"

    def _calculate_confidence(
        self,
        matched_points: List[MatchPoint],
        difference_points: List[DifferencePoint],
        reasoning_length: int,
    ) -> str:
        """计算置信度"""
        score = 0

        # 匹配点数量
        score += min(len(matched_points) * 10, 30)

        # 差异点影响
        critical_diffs = len([d for d in difference_points if d.severity == "critical"])
        score -= critical_diffs * 15
        score -= len(difference_points) * 5

        # 推理链长度
        score += min(reasoning_length * 5, 20)

        if score >= 60:
            return "high"
        elif score >= 30:
            return "medium"
        return "low"

    def _get_llm_explanation(
        self,
        customer_text: str,
        product_text: str,
        match_score: Optional[float],
    ) -> Optional[Dict[str, Any]]:
        """获取 LLM 增强解释"""
        prompt = f"""你是一个专业的技术产品匹配分析助手。请分析以下客户需求与产品描述的匹配情况。

客户需求：
{customer_text}

产品描述：
{product_text}

{f"已知匹配分数: {match_score}%" if match_score else ""}

请用以下 JSON 格式给出增强解释：
{{
    "summary": "一句话总结匹配情况",
    "reasoning_chain": ["推理步骤1", "推理步骤2", ...]
}}

只返回 JSON，不要有其他内容。"""

        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.post(
                    OLLAMA_API_URL,
                    json={
                        "model": self._model_name,
                        "prompt": prompt,
                        "stream": False,
                    },
                )
                response.raise_for_status()
                result = response.json()
                return self._parse_json_response(result.get("response", ""))
        except Exception as e:
            logger.warning(f"LLM 解释请求失败: {e}")
            return None

    def _parse_json_response(self, response: str) -> Optional[Dict[str, Any]]:
        """解析 JSON 响应"""
        import json
        import re

        json_match = re.search(r'\{[^}]+\}', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        return None

    def _extract_keywords(self, text: str) -> set:
        """提取关键词"""
        patterns = [
            r'(\d+)\s*[GgHhZz]',  # 频率、电压
            r'(\d+)\s*[TBGMK]B?',  # 存储、内存
            r'(\d+)寸',
            r'(\d+)路',
            r'(\d+)\s*[MmBbPp]',
            r'[A-Za-z0-9]+(?:[A-Z][a-z])+(?:[A-Z]{2,})?',
            r'★?[A-D]\d+',
        ]

        keywords = set()
        text_lower = text.lower()

        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            keywords.update(matches)

        key_terms = [
            "linux", "windows", "hdmi", "usb", "type-c", "网口", "接口",
            "系统", "处理器", "芯片", "显示屏", "摄像头", "电池", "内存",
            "存储", "网络", "蓝牙", "WiFi", "5G", "4G", "GPS", "NFC",
        ]
        for term in key_terms:
            if term in text_lower:
                keywords.add(term)

        return keywords

    def _find_semantic_matches(self, customer_kw: set, product_kw: set) -> Dict[str, float]:
        """查找语义相似匹配"""
        # 简单的语义匹配（基于相似词表）
        semantic_groups = {
            "屏幕": ["显示屏", "screen", "lcd", "oled", "面板"],
            "存储": ["硬盘", "ssd", "hdd", "storage", "磁盘"],
            "内存": ["ram", "dram", "memory"],
            "系统": ["os", "操作系统", "platform"],
            "网络": ["以太网", "ethernet", "lan", "网口"],
            "接口": ["port", "接口", "connector"],
        }

        matches = {}
        for customer in customer_kw:
            for product in product_kw:
                for group_name, synonyms in semantic_groups.items():
                    if any(syn in customer.lower() for syn in synonyms) and \
                       any(syn in product.lower() for syn in synonyms):
                        matches[customer] = 75.0
                        break

        return matches

    def _find_inferred_matches(
        self,
        customer_text: str,
        product_text: str,
        customer_kw: set,
        product_kw: set,
    ) -> Dict[str, tuple]:
        """查找推断匹配"""
        inferred = {}

        # 如果客户要求"便携"而产品有"轻薄"描述
        if any(w in customer_text.lower() for w in ["便携", "轻便", "mobile"]) and \
           any(w in product_text.lower() for w in ["轻薄", "轻便", "lightweight", "thin"]):
            inferred["便携性推断匹配"] = ("需要便携设备", "产品标注轻薄特性", 70.0)

        # 如果客户要求"高性能"而产品描述中有高性能相关词汇
        if any(w in customer_text.lower() for w in ["高性能", "强大", "high performance"]) and \
           any(w in product_text.lower() for w in ["高性能", "旗舰", "powerful", "性能强劲"]):
            inferred["性能推断匹配"] = ("需要高性能", "产品标注高性能", 80.0)

        return inferred

    def _extract_parameters(self, text: str) -> Dict[str, Any]:
        """提取参数"""
        params = {}

        # 提取数字+单位参数
        patterns = [
            (r'(\d+)\s*GHz', '频率'),
            (r'(\d+)\s*GB', '内存大小'),
            (r'(\d+)\s*TB', '存储大小'),
            (r'(\d+)\s*英寸', '屏幕尺寸'),
            (r'(\d+)\s*mAh', '电池容量'),
            (r'(\d+)\s*万像素', '摄像头像素'),
            (r'(\d+)\s*路', '路数'),
        ]

        for pattern, name in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                params[name] = match.group(1)

        return params

    def _values_match(self, param: str, val1: Any, val2: Any) -> bool:
        """判断值是否匹配"""
        try:
            v1 = float(str(val1).replace(',', ''))
            v2 = float(str(val2).replace(',', ''))
            # 考虑容差
            tolerance = max(abs(v1), abs(v2)) * 0.1
            return abs(v1 - v2) <= tolerance
        except (ValueError, TypeError):
            # 非数值比较
            return str(val1).lower() == str(val2).lower()

    def _assess_severity(self, param: str, value: Any) -> str:
        """评估严重程度"""
        critical_params = ["频率", "电压", "安全", "认证"]
        major_params = ["内存", "存储", "屏幕", "电池"]

        if param in critical_params:
            return "critical"
        elif param in major_params:
            return "major"
        return "minor"


# 全局实例
_explainer: Optional[MatchExplainer] = None


def get_explainer(llm_model_size: Literal["1.5B", "3B", "7B"] = "1.5B") -> MatchExplainer:
    global _explainer
    if _explainer is None or _explainer.llm_model_size != llm_model_size:
        _explainer = MatchExplainer(llm_model_size=llm_model_size)
    return _explainer