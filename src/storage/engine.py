"""DuckDB 查询引擎封装：支持 SQL 下推聚合与 DataFrame 视图"""

import os
import duckdb
import pandas as pd
from typing import Optional, Any


class QueryEngine:
    """基于 DuckDB 的 OLAP 查询引擎"""

    def __init__(self, parquet_path: str = "data/cleaned/cleaned_data.parquet"):
        self.parquet_path = parquet_path
        self._conn: Optional[duckdb.DuckDBPyConnection] = None

    @property
    def conn(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            self._conn = duckdb.connect()
        return self._conn

    def query(self, sql: str) -> pd.DataFrame:
        """执行 SQL 查询，返回 DataFrame"""
        return self.conn.execute(sql).fetchdf()

    def table(self) -> str:
        """返回带引用的表名，用于 SQL"""
        return f"read_parquet('{self.parquet_path}')"

    # ── 常用聚合查询 ──

    def city_salary_summary(self) -> pd.DataFrame:
        """各城市薪资中位数、均值、四分数"""
        sql = f"""
        SELECT
            city,
            COUNT(*) AS count,
            ROUND(MEDIAN(salary_min_k), 1) AS median_salary,
            ROUND(AVG(salary_min_k), 1) AS mean_salary,
            ROUND(PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY salary_min_k), 1) AS q1,
            ROUND(PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY salary_min_k), 1) AS q3,
            ROUND(AVG(salary_max_k), 1) AS mean_max_salary
        FROM {self.table()}
        GROUP BY city
        ORDER BY median_salary DESC
        """
        return self.query(sql)

    def industry_salary_summary(self) -> pd.DataFrame:
        """各行业薪资统计"""
        sql = f"""
        SELECT
            industry,
            COUNT(*) AS count,
            ROUND(MEDIAN(salary_min_k), 1) AS median_salary,
            ROUND(AVG(salary_min_k), 1) AS mean_salary
        FROM {self.table()}
        GROUP BY industry
        ORDER BY median_salary DESC
        """
        return self.query(sql)

    def experience_salary_summary(self) -> pd.DataFrame:
        """经验年数-薪资关系"""
        sql = f"""
        SELECT
            experience_years,
            COUNT(*) AS count,
            ROUND(MEDIAN(salary_min_k), 1) AS median_salary,
            ROUND(AVG(salary_min_k), 1) AS mean_salary
        FROM {self.table()}
        WHERE experience_years IS NOT NULL
        GROUP BY experience_years
        ORDER BY experience_years
        """
        return self.query(sql)

    def filter_view(self, city: Optional[str] = None, industry: Optional[str] = None,
                    exp_min: Optional[float] = None, exp_max: Optional[float] = None,
                    education: Optional[int] = None) -> pd.DataFrame:
        """带筛选条件的 DataFrame 视图"""
        conditions = []
        if city:
            conditions.append(f"city = '{city}'")
        if industry:
            conditions.append(f"industry = '{industry}'")
        if exp_min is not None:
            conditions.append(f"experience_years >= {exp_min}")
        if exp_max is not None:
            conditions.append(f"experience_years <= {exp_max}")
        if education is not None:
            conditions.append(f"education_level >= {education}")

        where_clause = " AND ".join(conditions) if conditions else "1=1"
        sql = f"SELECT * FROM {self.table()} WHERE {where_clause}"
        return self.query(sql)

    def get_kpi(self) -> dict:
        """驾驶舱 KPI 数据"""
        sql = f"""
        SELECT
            COUNT(*) AS total_jobs,
            COUNT(DISTINCT city) AS city_count,
            COUNT(DISTINCT company) AS company_count,
            ROUND(AVG(salary_min_k), 1) AS avg_salary,
            ROUND(MEDIAN(salary_min_k), 1) AS median_salary
        FROM {self.table()}
        """
        row = self.query(sql).iloc[0].to_dict()
        return {
            "total_jobs": int(row["total_jobs"]),
            "city_count": int(row["city_count"]),
            "company_count": int(row["company_count"]),
            "avg_salary": float(row["avg_salary"]),
            "median_salary": float(row["median_salary"]),
        }

    def get_skills_data(self) -> pd.DataFrame:
        """技能标签频次统计"""
        sql = f"""
        SELECT skills FROM {self.table()}
        """
        df = self.query(sql)
        # 在 Python 层展开技能标签
        skill_list = []
        for row in df.itertuples():
            if row.skills:
                for s in str(row.skills).split(";"):
                    s = s.strip()
                    if s:
                        skill_list.append(s)
        if not skill_list:
            return pd.DataFrame(columns=["skill", "count"])

        result = pd.Series(skill_list).value_counts().reset_index()
        result.columns = ["skill", "count"]
        return result

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def __del__(self):
        self.close()
