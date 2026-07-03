"""经验与学历边际价值模块

经验-薪资曲线（多项式回归/Lowess 拟合），学历等级边际效应。
"""

import math
import pandas as pd
import numpy as np
from typing import Any, Dict, List

from .base import BaseAnalyzer


class ExperienceValueAnalyzer(BaseAnalyzer):
    """经验与学历边际价值分析"""

    @property
    def name(self) -> str:
        return "experience_value"

    def required_fields(self) -> List[str]:
        return ["experience_years", "education_level", "salary_min_k"]

    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "experience_curve": {"type": "array"},
                "education_marginal": {"type": "array"},
            }
        }

    def analyze(self, df: pd.DataFrame, **params) -> Dict[str, Any]:
        df = df.dropna(subset=["salary_min_k"]).copy()

        # ── 经验-薪资曲线 ──
        exp_df = df.dropna(subset=["experience_years"])
        if not exp_df.empty:
            # 按经验年数分组计算中位数
            curve = (
                exp_df.groupby("experience_years")["salary_min_k"]
                .agg(["count", "median", "mean", "std"])
                .round(1)
                .reset_index()
            )
            curve.columns = ["experience_years", "count", "median_salary", "mean_salary", "std_salary"]
            curve["count"] = curve["count"].astype(int)

            # 多项式回归拟合（3 次）
            if len(curve) >= 4:
                x = curve["experience_years"].values
                y = curve["median_salary"].values
                coeffs = np.polyfit(x, y, 3)
                curve["fitted"] = np.polyval(coeffs, x).round(1)
            else:
                curve["fitted"] = curve["median_salary"]
            experience_curve = curve.to_dict("records")
        else:
            experience_curve = []

        # ── 在 dict 层面替换 NaN 为 None，确保 JSON 可序列化 ──
        for rec in experience_curve:
            for k, v in list(rec.items()):
                if isinstance(v, float) and math.isnan(v):
                    rec[k] = None

        # ── 学历边际效应 ──
        edu_df = df.dropna(subset=["education_level"])
        EDU_LABELS = {5: "博士", 4: "硕士", 3: "本科", 2: "大专", 1: "高中"}
        if not edu_df.empty:
            edu_stats = (
                edu_df.groupby("education_level")["salary_min_k"]
                .agg(["count", "median", "mean", "std"])
                .round(1)
                .reset_index()
            )
            edu_stats.columns = ["education_level", "count", "median_salary", "mean_salary", "std_salary"]
            edu_stats["count"] = edu_stats["count"].astype(int)
            edu_stats["education_label"] = edu_stats["education_level"].map(EDU_LABELS).fillna("其他")

            # 边际效应（以"本科"为基准）
            base = edu_stats[edu_stats["education_level"] == 3]
            base_median = base["median_salary"].values[0] if not base.empty else None
            if base_median:
                edu_stats["marginal_effect"] = (
                    edu_stats["median_salary"] - base_median
                ).round(1)
                edu_stats["marginal_pct"] = (
                    (edu_stats["median_salary"] - base_median) / base_median * 100
                ).round(1)
            else:
                edu_stats["marginal_effect"] = 0
                edu_stats["marginal_pct"] = 0

            education_marginal = edu_stats.to_dict("records")
        else:
            education_marginal = []

        # ── 在 dict 层面替换 NaN 为 None ──
        for rec in education_marginal:
            for k, v in list(rec.items()):
                if isinstance(v, float) and math.isnan(v):
                    rec[k] = None

        return {
            "experience_curve": experience_curve,
            "education_marginal": education_marginal,
        }
