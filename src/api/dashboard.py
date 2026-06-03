"""驾驶舱路由组"""

import pandas as pd
from fastapi import APIRouter, Query
from src.storage.engine import QueryEngine
from src.storage.cache import cached
from src.analytics.registry import AnalyzerRegistry

router = APIRouter()
engine = QueryEngine()


@router.get("/kpi")
@cached
def get_kpi():
    """驾驶舱 KPI 卡片数据"""
    return engine.get_kpi()


@router.get("/city-heatmap")
@cached
def get_city_heatmap():
    """城市薪资热力图数据"""
    df = engine.city_salary_summary()
    return df.to_dict("records")


@router.get("/industry-top")
@cached
def get_industry_top(limit: int = Query(8, ge=1, le=20)):
    """行业薪资 TOP N"""
    df = engine.industry_salary_summary()
    return df.head(limit).to_dict("records")


@router.get("/experience-salary")
@cached
def get_experience_salary():
    """经验-薪资概览曲线"""
    df = engine.experience_salary_summary()
    return df.to_dict("records")


@router.get("/skill-wordcloud")
@cached
def get_skill_wordcloud(limit: int = Query(50, ge=10, le=200)):
    """技能词云数据"""
    df = engine.get_skills_data()
    return df.head(limit).to_dict("records")


@router.get("/job-trend")
@cached
def get_job_trend():
    """职位发布趋势（模拟数据不包含多期，返回空）"""
    return {"message": "需要多期数据支持，当前为静态数据集"}
