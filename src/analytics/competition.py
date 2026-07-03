"""岗位竞争度指数模块

定义供给集中度比值 R = (城市某岗位供给占比) / (全国该岗位供给占比)。
对外展示为"市场供给充裕度"，附带解释说明。
"""

import math
import pandas as pd
from typing import Any, Dict, List

from .base import BaseAnalyzer


# 分级标准
R_THRESHOLDS = [
    (0, 0.5, "极度稀缺", "该城市该岗位的供给密度远低于全国平均水平，求职者议价空间大。"),
    (0.5, 0.8, "供不应求", "该城市该岗位的供给密度低于全国平均水平，人才竞争相对温和。"),
    (0.8, 1.2, "供需均衡", "该城市该岗位的供给密度与全国平均水平基本持平。"),
    (1.2, float("inf"), "供给充足", "该城市该岗位的供给密度高于全国平均水平，求职者面临更多竞争。"),
]

DISCLAIMER = (
    "⚠ 说明：本指标基于公开招聘数据的供给端统计（岗位数量占比），"
    "反映的是该城市该岗位相对于全国的市场供给充裕程度，"
    "并非真实的求职者投递竞争比，仅供参考。"
)


class CompetitionAnalyzer(BaseAnalyzer):
    """岗位竞争度指数分析"""

    @property
    def name(self) -> str:
        return "competition"

    def required_fields(self) -> List[str]:
        return ["city", "title"]

    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "city_job_competition": {"type": "array"},
                "disclaimer": {"type": "string"},
            }
        }

    def analyze(self, df: pd.DataFrame, **params) -> Dict[str, Any]:
        df = df.dropna(subset=["city", "title"]).copy()

        # 全国各岗位供给占比
        national = df["title"].value_counts(normalize=True).reset_index()
        national.columns = ["title", "national_share"]

        # 各城市各岗位供给占比
        city_job = (
            df.groupby(["city", "title"])
            .size()
            .reset_index(name="count")
        )
        city_total = df.groupby("city").size().reset_index(name="city_total")
        city_job = city_job.merge(city_total, on="city")
        city_job["city_share"] = city_job["count"] / city_job["city_total"]

        # 合并计算 R 值
        city_job = city_job.merge(national, on="title")
        # 安全除法：national_share 为 0 时 R 为 inf
        city_job["R"] = (
            city_job["city_share"] / city_job["national_share"].replace(0, float("nan"))
        )
        # 替换 NaN / Inf 为 NaN（pandas round 后仍是 NaN）
        city_job["R"] = city_job["R"].round(2)

        # 分级（NaN-safe）
        def classify(r: float) -> dict:
            if not isinstance(r, (int, float)) or math.isnan(r) or math.isinf(r):
                return {"level": "未知", "description": "数据不足以计算竞争度指数"}
            for lo, hi, label, desc in R_THRESHOLDS:
                if lo <= r < hi:
                    return {"level": label, "description": desc}
            return {"level": "未知", "description": "R 值超出分级范围"}

        results = []
        for _, row in city_job.iterrows():
            r_val = row["R"]
            cls = classify(r_val)
            # NaN→None 确保 JSON 可序列化
            safe_r = None if (isinstance(r_val, float) and math.isnan(r_val)) else r_val
            results.append({
                "city": row["city"],
                "title": row["title"],
                "count": int(row["count"]),
                "city_share": round(row["city_share"], 4),
                "national_share": round(row["national_share"], 4),
                "R": safe_r,
                "supply_level": cls["level"],
                "detail": cls["description"],
            })

        results.sort(key=lambda x: x["R"], reverse=True)

        return {
            "city_job_competition": results,
            "disclaimer": DISCLAIMER,
        }
