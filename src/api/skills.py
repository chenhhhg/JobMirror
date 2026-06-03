"""技能网络路由"""

import pandas as pd
from fastapi import APIRouter, Query, HTTPException

from src.storage.engine import QueryEngine
from src.storage.cache import cached
from src.analytics.registry import AnalyzerRegistry

router = APIRouter()
engine = QueryEngine()

# 注册发现状态
_registry_loaded = False


def _ensure_registry():
    global _registry_loaded
    if not _registry_loaded:
        AnalyzerRegistry.discover("src.analytics")
        _registry_loaded = True


@router.get("/list")
@cached
def get_skill_list(min_freq: int = Query(5, ge=1)):
    """技能列表（按频次排序）"""
    df = engine.get_skills_data()
    df = df[df["count"] >= min_freq].sort_values("count", ascending=False)
    return df.to_dict("records")


@router.get("/hotness")
@cached
def get_skill_hotness(limit: int = Query(30, ge=5, le=100)):
    """热门技能排行"""
    df = engine.get_skills_data()
    return df.head(limit).to_dict("records")


@router.get("/network")
@cached
def get_skill_network():
    """技能共现网络 + 溢价数据"""
    df = pd.read_parquet(engine.parquet_path)
    _ensure_registry()
    analyzer = AnalyzerRegistry.get("skill_network")
    result = analyzer.analyze(df)
    return {
        "nodes": result.get("nodes", []),
        "edges": result.get("edges", []),
        "premiums": result.get("premiums", []),
    }


@router.get("/{skill_name}")
@cached
def get_skill_detail(skill_name: str):
    """单个技能详情"""
    df = pd.read_parquet(engine.parquet_path)

    # 包含该技能的记录
    mask = df["skills"].str.contains(skill_name, na=False)
    skill_df = df[mask]

    if skill_df.empty:
        raise HTTPException(status_code=404, detail=f"技能 '{skill_name}' 未找到")

    # 共现技能
    co_skills = {}
    for _, row in skill_df.iterrows():
        skills_str = row.get("skills", "")
        if isinstance(skills_str, str) and skills_str:
            for s in skills_str.split(";"):
                s = s.strip()
                if s and s != skill_name:
                    co_skills[s] = co_skills.get(s, 0) + 1
    top_co = sorted(co_skills.items(), key=lambda x: -x[1])[:20]

    return {
        "skill": skill_name,
        "count": len(skill_df),
        "avg_salary": round(skill_df["salary_min_k"].mean(), 1),
        "median_salary": round(skill_df["salary_min_k"].median(), 1),
        "top_cities": skill_df["city"].value_counts().head(5).to_dict(),
        "top_co_occurring": [{"skill": s, "count": c} for s, c in top_co],
    }
