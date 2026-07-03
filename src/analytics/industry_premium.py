"""行业与公司属性溢价模块

按行业、公司规模、融资阶段分组，计算平均薪资与分布。
"""

import math
import pandas as pd
from typing import Any, Dict, List

from .base import BaseAnalyzer


class IndustryPremiumAnalyzer(BaseAnalyzer):
    """行业与公司属性溢价分析"""

    @property
    def name(self) -> str:
        return "industry_premium"

    def required_fields(self) -> List[str]:
        return ["industry", "company_size", "funding_stage", "salary_min_k"]

    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "by_industry": {"type": "array"},
                "by_company_size": {"type": "array"},
                "by_funding_stage": {"type": "array"},
            }
        }

    def analyze(self, df: pd.DataFrame, **params) -> Dict[str, Any]:
        df = df.dropna(subset=["salary_min_k"]).copy()

        def _group_stats(groupby_col: str) -> list:
            valid = df.dropna(subset=[groupby_col])
            if valid.empty:
                return []
            stats = (
                valid.groupby(groupby_col)["salary_min_k"]
                .agg(["count", "median", "mean", "std", "min", "max"])
                .round(1)
                .sort_values("median", ascending=False)
                .reset_index()
            )
            stats.columns = ["group", "count", "median_salary", "mean_salary", "std_salary", "min_salary", "max_salary"]
            stats["count"] = stats["count"].astype(int)
            # 在 dict 层面替换 NaN 为 None，确保 JSON 可序列化
            records = stats.to_dict("records")
            for r in records:
                for k, v in r.items():
                    if isinstance(v, float) and math.isnan(v):
                        r[k] = None
            return records

        return {
            "by_industry": _group_stats("industry"),
            "by_company_size": _group_stats("company_size"),
            "by_funding_stage": _group_stats("funding_stage"),
        }
