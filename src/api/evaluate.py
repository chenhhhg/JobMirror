"""薪资评估器路由"""

import pandas as pd
import numpy as np
from typing import List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.storage.engine import QueryEngine
from src.model.loader import get_model_loader
from src.model.predictor import predict_salary
from src.model.explainer import explain_prediction

router = APIRouter()
engine = QueryEngine()

# 启动时尝试加载模型
_model_loader = get_model_loader()
_model_loader.load()


class EvaluateRequest(BaseModel):
    """评估请求"""
    city: str = Field(..., description="城市")
    title: str = Field(..., description="职位关键词")
    experience_years: float = Field(..., ge=0, le=30, description="经验年数")
    education_level: int = Field(..., ge=1, le=5, description="学历等级 (1-高中, 2-大专, 3-本科, 4-硕士, 5-博士)")
    skills: List[str] = Field(default_factory=list, description="技能列表")


@router.post("")
def evaluate(req: EvaluateRequest):
    """薪资评估：预测区间 + 市场定位 + 竞争力 + SHAP + 相似职位"""
    df = pd.read_parquet(engine.parquet_path)

    # 相似职位
    similar = df[df["city"] == req.city].copy()
    if similar.empty:
        raise HTTPException(status_code=404, detail=f"城市 '{req.city}' 暂无数据")

    # TODO: XGBoost 模型需要基于真实数据重新训练（当前模型在 mock 数据上训练）
    # 目前使用统计降级方案，后续 retrain 后切换回模型评估
    result = _evaluate_statistical(req, similar)

    # 相似职位列表（两个分支共用）
    similar_jobs = similar.head(10)[
        ["title", "company", "salary_min_k", "salary_max_k", "experience_years", "education"]
    ].copy()
    # 处理 NaN 值使之 JSON 可序列化
    similar_jobs["experience_years"] = similar_jobs["experience_years"].fillna(0).astype(float)
    similar_jobs["salary_min_k"] = similar_jobs["salary_min_k"].fillna(0).astype(float)
    similar_jobs["salary_max_k"] = similar_jobs["salary_max_k"].fillna(0).astype(float)
    similar_jobs["education"] = similar_jobs["education"].fillna("").astype(str)
    result["similar_jobs"] = similar_jobs.to_dict("records")

    return result


def _evaluate_with_model(req: EvaluateRequest, similar: pd.DataFrame) -> dict:
    """使用 XGBoost 模型评估"""
    preprocessor = _model_loader.preprocessor
    feature_names = preprocessor.get("feature_names_", []) if isinstance(preprocessor, dict) else []

    # 构建特征向量
    from src.cleaning.skill_extractor import SkillExtractor
    skill_ext = SkillExtractor("data/skill_vocab.json")

    # 构建 full feature vector（全 0，按 feature_names 顺序填充）
    features = np.zeros(len(feature_names))
    for i, name in enumerate(feature_names):
        if name == "experience_years":
            features[i] = req.experience_years
        elif name == "education_level":
            features[i] = req.education_level
        elif name.startswith("city_"):
            city_name = name.replace("city_", "")
            if city_name == req.city:
                features[i] = 1.0
        elif name.startswith("ind_"):
            # 默认行业为 0（所有行业 one-hot 均 0）
            pass
        elif name in skill_ext.name_to_standard:
            # 技能 one-hot
            if name in req.skills or name.lower() in [s.lower() for s in req.skills]:
                features[i] = 1.0

    # 预测
    prediction = predict_salary(features.reshape(1, -1))
    shap_data = explain_prediction(features.reshape(1, -1))

    # 市场百分位
    all_salaries = similar["salary_min_k"].dropna().sort_values()
    percentile = round((all_salaries <= prediction["median"]).mean() * 100, 1)

    # 竞争力
    city_avg = similar["salary_min_k"].mean()
    competitiveness = round(prediction["median"] / city_avg * 100, 1) if city_avg else 0

    return {
        "prediction": prediction,
        "market_position": {
            "percentile": percentile,
            "city_avg_salary": round(city_avg, 1),
            "competitiveness_index": competitiveness,
            "level": _competitiveness_level(competitiveness),
        },
        "shap_data": shap_data,
        "model": "xgboost",
    }


def _evaluate_statistical(req: EvaluateRequest, similar: pd.DataFrame) -> dict:
    """无模型时的统计降级方案"""
    # 相近经验
    exp_group = similar[
        (similar["experience_years"] >= req.experience_years - 1) &
        (similar["experience_years"] <= req.experience_years + 1)
    ]
    if exp_group.empty:
        exp_group = similar

    salaries = exp_group["salary_min_k"].dropna()
    predicted_median = _safe_round(salaries.median(), 1)
    p20 = _safe_round(salaries.quantile(0.2), 1)
    p80 = _safe_round(salaries.quantile(0.8), 1)

    all_salaries = similar["salary_min_k"].dropna().sort_values()
    percentile = _safe_round((all_salaries <= predicted_median).mean() * 100, 1)
    city_avg = _safe_round(similar["salary_min_k"].mean(), 1)
    competitiveness = _safe_round(predicted_median / city_avg * 100, 1) if city_avg and city_avg > 0 else 0

    base = _safe_round(salaries.mean(), 1)
    shap_data = {
        "base_value": base,
        "predicted": predicted_median,
        "features": [
            {"name": "经验年数", "value": req.experience_years, "contribution": _safe_round(predicted_median * 0.3, 1)},
            {"name": "学历等级", "value": req.education_level, "contribution": _safe_round(predicted_median * 0.15, 1)},
            {"name": "城市", "value": req.city, "contribution": _safe_round(predicted_median * 0.2, 1)},
        ],
    }

    return {
        "prediction": {"median": predicted_median, "p20": p20, "p80": p80},
        "market_position": {
            "percentile": percentile,
            "city_avg_salary": city_avg,
            "competitiveness_index": competitiveness,
            "level": _competitiveness_level(competitiveness),
        },
        "shap_data": shap_data,
        "model": "statistical",
    }


def _safe_round(val, digits=1):
    """安全四舍五入，处理 NaN/None"""
    if val is None or (isinstance(val, float) and (val != val)):
        return 0.0
    return round(val, digits)


def _competitiveness_level(index: float) -> str:
    if index >= 120:
        return "高竞争力"
    elif index >= 90:
        return "中等偏上"
    elif index >= 70:
        return "中等"
    else:
        return "需提升"
