"""
LLM 判读器 (Ollama 本地模型)
"""
import httpx
from typing import Dict, Any, Literal, Optional

from backend.config import config
from backend.utils.logger import setup_logger

logger = setup_logger("llm_judger")

# Ollama API 地址
OLLAMA_API_URL = "http://localhost:11434/api/generate"


class LLMJudger:
    """LLM 判读器"""

    def __init__(self, model_size: Literal["1.5B", "3B", "7B"] = None):
        self.model_size = model_size or config.LLM_DEFAULT_MODEL
        self._model_name = f"qwen2.5:{self.model_size.lower()}"

    def judge(
        self,
        customer_req_text: str,
        company_product_text: str,
    ) -> Dict[str, Any]:
        """
        LLM 判读两个技术参数描述是否匹配

        Args:
            customer_req_text: 客户技术参数
            company_product_text: 公司产品技术参数

        Returns:
            包含 score (0-100) 和 reason (判断依据) 的字典
        """
        try:
            return self._judge_with_ollama(customer_req_text, company_product_text)
        except Exception as e:
            logger.error(f"LLM 判读失败: {e}")
            return self._default_judge(customer_req_text, company_product_text)

    def _judge_with_ollama(
        self,
        customer_req_text: str,
        company_product_text: str,
    ) -> Dict[str, Any]:
        """使用 Ollama Qwen2.5 进行判读"""
        prompt = f"""你是一个专业的技术产品匹配分析助手。请判断以下两个技术参数描述是否匹配。

客户需求技术参数：
{customer_req_text}

公司产品技术参数：
{company_product_text}

请分析并给出：
1. 匹配度分数 (0-100)
2. 判断理由（指出匹配点和差异点）

请用以下 JSON 格式回复：
{{"score": 分数, "reason": "判断理由"}}"""

        try:
            with httpx.Client(timeout=180.0) as client:
                response = client.post(
                    OLLAMA_API_URL,
                    json={
                        "model": self._model_name,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": config.LLM_TEMPERATURE,
                            "num_predict": config.LLM_MAX_TOKENS,
                        },
                    },
                )
                response.raise_for_status()
                result = response.json()
                return self._parse_response(result.get("response", ""))
        except httpx.ConnectError:
            logger.error("Ollama 服务未启动，请运行: ollama serve")
            return self._default_judge(customer_req_text, company_product_text)
        except httpx.TimeoutException:
            logger.error("Ollama 请求超时")
            return self._default_judge(customer_req_text, company_product_text)

    def _parse_response(self, response: str) -> Dict[str, Any]:
        """解析 JSON 响应"""
        import json
        import re

        # 尝试提取 JSON
        json_match = re.search(r'\{[^}]+\}', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        # 备用解析：提取 score
        score_match = re.search(r'score["\s:]+(\d+\.?\d*)', response, re.IGNORECASE)
        score = float(score_match.group(1)) if score_match else 50.0

        return {
            "score": min(100, max(0, score)),
            "reason": response[:500] if response else "无法解析响应",
        }

    def _default_judge(self, customer_req_text: str, company_product_text: str) -> Dict[str, Any]:
        """默认判读（当 LLM 不可用时）"""
        return {
            "score": 50.0,
            "reason": "LLM 模型未加载，使用默认分数",
        }

    def generate_reasoning(
        self,
        customer_req_text: str,
        company_product_text: str,
    ) -> str:
        """生成详细的匹配推理"""
        result = self.judge(customer_req_text, company_product_text)
        return result.get("reason", "")


# 便捷函数
def judge_match(
    customer_req_text: str,
    company_product_text: str,
    model_size: Literal["1.5B", "3B", "7B"] = None,
) -> Dict[str, Any]:
    """便捷函数：判读两个技术参数是否匹配"""
    judger = LLMJudger(model_size=model_size)
    return judger.judge(customer_req_text, company_product_text)
