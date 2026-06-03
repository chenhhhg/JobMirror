"""城市薪资梯度模块

计算各城市薪资中位数、均值、四分位数。
使用 Mann-Whitney U 检验进行两两城市比较，Benjamini-Hochberg FDR 校正。
"""

import pandas as pd
import numpy as np
from scipy.stats import mannwhitneyu
from itertools import combinations
from typing import Any, Dict, List

from .base import BaseAnalyzer


class CitySalaryAnalyzer(BaseAnalyzer):
    """城市薪资梯度分析"""

    @property
    def name(self) -> str:
        return "city_salary"

    def required_fields(self) -> List[str]:
        return ["city", "salary_min_k"]

    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "city_rankings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "city": {"type": "string"},
                            "count": {"type": "integer"},
                            "median_salary": {"type": "number"},
                            "mean_salary": {"type": "number"},
                            "q1": {"type": "number"},
                            "q3": {"type": "number"},
                        }
                    }
                },
                "pairwise_comparisons": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "city_a": {"type": "string"},
                            "city_b": {"type": "string"},
                            "p_value_raw": {"type": "number"},
                            "p_value_corrected": {"type": "number"},
                            "significant": {"type": "boolean"},
                        }
                    }
                }
            }
        }

    def analyze(self, df: pd.DataFrame, **params) -> Dict[str, Any]:
        df = df.dropna(subset=["city", "salary_min_k"]).copy()

        # 城市薪资排序
        city_stats = (
            df.groupby("city")["salary_min_k"]
            .agg(["count", "median", "mean", lambda x: x.quantile(0.25), lambda x: x.quantile(0.75)])
            .rename(columns={"<lambda_0>": "q1", "<lambda_1>": "q3"})
            .round(1)
            .sort_values("median", ascending=False)
            .reset_index()
        )
        city_stats.columns = ["city", "count", "median_salary", "mean_salary", "q1", "q3"]
        city_stats["count"] = city_stats["count"].astype(int)

        # 两两比较：Mann-Whitney U + FDR 校正
        cities = city_stats["city"].tolist()
        p_values = []
        comparisons = []

        for city_a, city_b in combinations(cities, 2):
            a_salaries = df[df["city"] == city_a]["salary_min_k"].dropna()
            b_salaries = df[df["city"] == city_b]["salary_min_k"].dropna()
            if len(a_salaries) < 2 or len(b_salaries) < 2:
                continue
            try:
                _, p = mannwhitneyu(a_salaries, b_salaries, alternative="two-sided")
            except ValueError:
                p = 1.0
            p_values.append({"city_a": city_a, "city_b": city_b, "p_value": p})

        # Benjamini-Hochberg FDR 校正
        if p_values:
            p_vals = np.array([pv["p_value"] for pv in p_values])
            n = len(p_vals)
            sorted_idx = np.argsort(p_vals)
            ranks = np.argsort(sorted_idx) + 1  # 排名从 1 开始
            corrected = np.minimum(p_vals * n / ranks, 1.0)
            # 确保单调性
            for i in range(n - 2, -1, -1):
                corrected[i] = min(corrected[i], corrected[i + 1])

            for i, pv in enumerate(p_values):
                comparisons.append({
                    "city_a": pv["city_a"],
                    "city_b": pv["city_b"],
                    "p_value_raw": round(pv["p_value"], 6),
                    "p_value_corrected": round(corrected[i], 6),
                    "significant": bool(corrected[i] < 0.05),
                })

        return {
            "city_rankings": city_stats.to_dict("records"),
            "pairwise_comparisons": comparisons,
        }
