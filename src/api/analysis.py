"""多维分析与模块发现路由"""

from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from src.storage.engine import QueryEngine
from src.storage.cache import cached
from src.analytics.registry import AnalyzerRegistry

router = APIRouter()
engine = QueryEngine()

# 启动时注册分析模块
_registry_loaded = False


def _ensure_registry():
    global _registry_loaded
    if not _registry_loaded:
        AnalyzerRegistry.discover("src.analytics")
        _registry_loaded = True


@router.get("/modules")
@cached
def list_modules():
    """返回所有已注册分析模块的元数据"""
    _ensure_registry()
    return {"modules": AnalyzerRegistry.list_modules()}


@router.get("/overview")
@cached
def get_overview(
    city: Optional[str] = Query(None, description="城市名称"),
    industry: Optional[str] = Query(None, description="行业类别"),
    exp_min: Optional[float] = Query(None, ge=0, description="最小经验年数"),
    exp_max: Optional[float] = Query(None, ge=0, description="最大经验年数"),
    education: Optional[int] = Query(None, ge=1, le=5, description="学历等级"),
):
    """多维分析概览：按条件筛选后返回薪资分布、经验-薪资散点、学历分布、公司规模箱线图"""
    df = engine.filter_view(city, industry, exp_min, exp_max, education)

    if df.empty:
        return {"total": 0, "salary_distribution": [], "experience_scatter": [],
                "education_distribution": [], "company_size_box": []}

    # 薪资直方图
    salary_hist = df["salary_min_k"].describe().to_dict()

    # 经验-薪资散点
    scatter = df[["experience_years", "salary_min_k"]].dropna().to_dict("records")

    # 学历分布
    edu_labels = {1: "高中", 2: "大专", 3: "本科", 4: "硕士", 5: "博士"}
    edu_dist = df["education_level"].value_counts().reset_index()
    edu_dist.columns = ["level", "count"]
    edu_dist["label"] = edu_dist["level"].map(edu_labels)
    edu_dist = edu_dist.sort_values("level").to_dict("records")

    # 公司规模箱线图数据
    size_box = (
        df.groupby("company_size")["salary_min_k"]
        .agg(["count", "min", "median", "max"])
        .round(1)
        .reset_index()
        .to_dict("records")
    )

    # 加上 q1/q3（单独计算）
    size_q = df.groupby("company_size")["salary_min_k"].quantile([0.25, 0.75]).unstack()
    size_q.columns = ["q1", "q3"]
    size_q = size_q.round(1).reset_index()
    size_box_with_q = []
    for row in size_box:
        city_name = row["company_size"]
        q_row = size_q[size_q["company_size"] == city_name]
        if not q_row.empty:
            row["q1"] = q_row.iloc[0]["q1"]
            row["q3"] = q_row.iloc[0]["q3"]
        else:
            row["q1"] = row["min"]
            row["q3"] = row["max"]
        size_box_with_q.append(row)

    return {
        "total": len(df),
        "salary_distribution": salary_hist,
        "experience_scatter": scatter,
        "education_distribution": edu_dist,
        "company_size_box": size_box_with_q,
    }


@router.get("/{module_name}")
@cached
def run_analysis(
    module_name: str,
    city: Optional[str] = Query(None),
    industry: Optional[str] = Query(None),
    exp_min: Optional[float] = Query(None, ge=0),
    exp_max: Optional[float] = Query(None, ge=0),
    education: Optional[int] = Query(None, ge=1, le=5),
):
    """运行指定分析模块"""
    _ensure_registry()
    try:
        analyzer = AnalyzerRegistry.get(module_name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"分析模块 '{module_name}' 不存在")

    df = engine.filter_view(city, industry, exp_min, exp_max, education)
    result = analyzer.analyze(df)
    return {"module": module_name, "total_records": len(df), "result": result}
