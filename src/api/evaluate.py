"""薪资评估器路由"""

import pickle
import os
import pandas as pd
from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.storage.engine import QueryEngine
from src.analytics.registry import AnalyzerRegistry

router = APIRouter()
engine = QueryEngine()


class EvaluateRequest(BaseModel):
    """评估请求"""
    city: str = Field(..., description="城市")
    title: str = Field(..., description="职位关键词")
    experience_years: float = Field(..., ge=0, le=30, description="经验年数")
    education_level: int = Field(..., ge=1, le=5, description="学历等级 (1-高中, 2-大专, 3-本科, 4-硕士, 5-博士)")
    skills: List[str] = Field(default_factory=list, description="技能列表")


@router.post("")
def evaluate(req: EvaluateRequest):
    """薪资评估：预测区间 + 市场定位 + 竞争力 + 相似职位

    注：完整版需要加载 XGBoost 模型（阶段六完成后）。
    当前使用基于模拟数据的统计近似。
    """
    df = pd.read_parquet(engine.parquet_path)

    # 1. 相似职位筛选
    similar = df[
        (df["city"] == req.city) &
        (df["education_level"] == req.education_level)
    ].copy()

    if similar.empty:
        # 兜底：只用城市
        similar = df[df["city"] == req.city].copy()

    if similar.empty:
        raise HTTPException(status_code=404, detail=f"城市 '{req.city}' 暂无数据")

    # 2. 基于经验年数估算薪资
    exp_group = similar[
        (similar["experience_years"] >= req.experience_years - 1) &
        (similar["experience_years"] <= req.experience_years + 1)
    ]

    if exp_group.empty:
        exp_group = similar

    # 3. 预测区间
    salaries = exp_group["salary_min_k"].dropna()
    if salaries.empty:
        raise HTTPException(status_code=404, detail="无匹配的薪资数据")

    predicted_median = round(salaries.median(), 1)
    p20 = round(salaries.quantile(0.2), 1)
    p80 = round(salaries.quantile(0.8), 1)

    # 4. 市场百分位
    all_salaries = similar["salary_min_k"].dropna().sort_values()
    percentile = round((all_salaries <= predicted_median).mean() * 100, 1)

    # 5. 竞争力指数（基于学历+经验匹配度）
    city_avg = similar["salary_min_k"].mean()
    competitiveness = round(predicted_median / city_avg * 100, 1) if city_avg else 0

    # 6. 相似职位列表
    similar_jobs = similar.head(10)[
        ["title", "company", "salary_min_k", "salary_max_k", "experience_years", "education"]
    ].to_dict("records")

    # 7. SHAP 数据（占位，模型训练后替换）
    shap_data = {
        "base_value": round(salaries.mean(), 1),
        "features": [
            {"name": "经验年数", "value": req.experience_years, "contribution": round(predicted_median * 0.3, 1)},
            {"name": "学历等级", "value": req.education_level, "contribution": round(predicted_median * 0.15, 1)},
            {"name": "城市", "value": req.city, "contribution": round(predicted_median * 0.2, 1)},
            {"name": "技能", "value": ", ".join(req.skills[:3]), "contribution": round(predicted_median * 0.1, 1)},
        ],
        "predicted": predicted_median,
    }

    return {
        "prediction": {
            "median": predicted_median,
            "p20": p20,
            "p80": p80,
        },
        "market_position": {
            "percentile": percentile,
            "city_avg_salary": round(city_avg, 1),
            "competitiveness_index": competitiveness,
            "level": _competitiveness_level(competitiveness),
        },
        "shap_data": shap_data,
        "similar_jobs": similar_jobs,
    }


def _competitiveness_level(index: float) -> str:
    if index >= 120:
        return "高竞争力"
    elif index >= 90:
        return "中等偏上"
    elif index >= 70:
        return "中等"
    else:
        return "需提升"
