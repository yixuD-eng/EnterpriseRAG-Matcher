"""
类别规则管理 API
"""
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.models.category_rules import (
    CategoryRule,
    CategoryRuleList,
    CategoryRuleCreate,
    CategoryRuleUpdate,
    CategoryRuleResponse,
    ActivateRuleResponse,
)
from backend.services.category_rule_manager import get_category_rule_manager
from backend.utils.logger import setup_logger

logger = setup_logger("api.category_rules")
router = APIRouter()


@router.get("/rules", response_model=CategoryRuleList)
async def get_all_rules():
    """获取所有类别规则"""
    try:
        manager = get_category_rule_manager()
        rules = manager.get_all_rules()
        return CategoryRuleList(rules=rules, total=len(rules))
    except Exception as e:
        logger.error(f"获取规则列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rules", response_model=CategoryRuleResponse)
async def create_rule(request: CategoryRuleCreate):
    """创建类别规则"""
    try:
        manager = get_category_rule_manager()
        rule = manager.create_rule(request)
        return CategoryRuleResponse(success=True, rule=rule, message="规则创建成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"创建规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/rules/{category}", response_model=CategoryRuleResponse)
async def get_rule(category: str):
    """获取指定类别规则"""
    try:
        manager = get_category_rule_manager()
        rule = manager.get_rule(category)
        if not rule:
            raise HTTPException(status_code=404, detail=f"规则不存在: {category}")
        return CategoryRuleResponse(success=True, rule=rule)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/rules/{category}", response_model=CategoryRuleResponse)
async def update_rule(category: str, request: CategoryRuleUpdate):
    """更新类别规则"""
    try:
        manager = get_category_rule_manager()
        rule = manager.update_rule(category, request)
        if not rule:
            raise HTTPException(status_code=404, detail=f"规则不存在: {category}")
        return CategoryRuleResponse(success=True, rule=rule, message="规则更新成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/rules/{category}", response_model=CategoryRuleResponse)
async def delete_rule(category: str):
    """删除类别规则"""
    try:
        manager = get_category_rule_manager()
        success = manager.delete_rule(category)
        if not success:
            raise HTTPException(status_code=404, detail=f"规则不存在: {category}")
        return CategoryRuleResponse(success=True, message="规则删除成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rules/{category}/activate", response_model=ActivateRuleResponse)
async def activate_rule(category: str):
    """激活类别规则"""
    try:
        manager = get_category_rule_manager()
        rule = manager.activate_rule(category)
        if not rule:
            raise HTTPException(status_code=404, detail=f"规则不存在: {category}")
        return ActivateRuleResponse(
            success=True,
            rule_id=rule.rule_id,
            is_active=rule.is_active,
            message=f"规则 '{category}' 已激活",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"激活规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rules/{category}/deactivate", response_model=ActivateRuleResponse)
async def deactivate_rule(category: str):
    """停用类别规则"""
    try:
        manager = get_category_rule_manager()
        rule = manager.deactivate_rule(category)
        if not rule:
            raise HTTPException(status_code=404, detail=f"规则不存在: {category}")
        return ActivateRuleResponse(
            success=True,
            rule_id=rule.rule_id,
            is_active=rule.is_active,
            message=f"规则 '{category}' 已停用",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"停用规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))