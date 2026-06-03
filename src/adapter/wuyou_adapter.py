"""前程无忧数据适配器：将原始 dict 转换为 StandardJob"""

from src.adapter.models import StandardJob
from src.adapter.base import BaseAdapter
from typing import List, Optional, Callable, Any
from datetime import datetime
from dataclasses import dataclass, field, asdict

class WuyouAdapter:
    """前程无忧适配器：将解析后的字典转为 StandardJob"""

    # 字段优先级映射表
    FIELD_MAP = {
        "title":          ["title", "jobName", "positionName", "jobname"],
        "company":        ["company", "companyName", "fullCompanyName", "brandName", "companyname"],
        "city":           ["city", "cityName", "workCity", "jobAreaString"],
        "district":       ["district", "area", "workArea", "region"],
        "source_url":     ["source_url", "jobDetailUrl", "jobUrl", "link"],
        "salary_raw":     ["salary_raw", "salary", "provideSalaryString", "salaryDesc", "provideSalary", "salaryRange"],
        "industry_raw":   ["industry_raw", "companyType", "companyTypeString", "industry", "industryType"],
        "company_size":   ["company_size", "companySize", "companySizeString", "scale", "brandScale", "brandScaleName", "scaleName"],
        "funding_stage":  ["funding_stage", "brandStage", "brandStageName", "fundingStage", "financeStage"],
        "experience":     ["experience", "workYearString", "workYear", "workExperience", "requireExperience"],
        "education":      ["education", "degree", "degreeString", "educationLevel", "eduLevel", "requireDegree"],
        "job_description":["job_description", "jobDesc", "jobDescribe", "description", "detail", "jobDescription"],
        "publish_date":   ["publish_date", "updatedDate", "updateDateTime", "publishDate", "pubDate", "updated_date"],
    }

    def adapt(self, raw_data: dict) -> StandardJob:
        """将前程无忧原始字段转换为标准职位对象"""
        r = self._create_resolver(raw_data)

        city_raw = r(*self.FIELD_MAP["city"])
        city = self._clean_city(city_raw)

        return StandardJob(
            title=r(*self.FIELD_MAP["title"]),
            company=r(*self.FIELD_MAP["company"]),
            city=city,
            district=r(*self.FIELD_MAP["district"]),
            source="wuyou",
            source_url=r(*self.FIELD_MAP["source_url"]),
            salary_raw=r(*self.FIELD_MAP["salary_raw"]),
            salary_min_k=None,          # 后续可在此处解析数值
            salary_max_k=None,
            industry="",                # 后续可做标准化
            industry_raw=r(*self.FIELD_MAP["industry_raw"]),
            company_size=r(*self.FIELD_MAP["company_size"]),
            funding_stage=r(*self.FIELD_MAP["funding_stage"]),
            experience=r(*self.FIELD_MAP["experience"]),
            experience_years=None,      # 后续可解析
            education=r(*self.FIELD_MAP["education"]),
            education_level=None,
            job_description=r(*self.FIELD_MAP["job_description"]),
            skills=self._resolve_skills(raw_data),
            publish_date=r(*self.FIELD_MAP["publish_date"]),
            # crawl_date 使用默认值，不需要显式传递
        )

    @staticmethod
    def _create_resolver(data: dict) -> Callable[..., str]:
        """返回一个按优先级取值的函数，确保返回字符串"""
        def getter(*keys: str) -> str:
            for k in keys:
                val = data.get(k)
                if val is not None and val != "":
                    # 如果已是字符串，直接返回；否则转字符串（避免列表/字典混入）
                    return val if isinstance(val, str) else str(val)
            return ""
        return getter

    @staticmethod
    def _clean_city(city_raw: str) -> str:
        """清洗城市字段：去除多级区域，仅保留主城市名"""
        if not city_raw:
            return ""
        return city_raw.split("-")[0].split(" ")[0].strip()

    @staticmethod
    def _resolve_skills(data: dict) -> List[str]:
        """从常见技能字段中提取技能列表，优先使用列表类型"""
        for key in ("skills", "tags", "skillLabel", "skillLabels", "skillNames", "skillTag", "skillTags"):
            val = data.get(key)
            if val:
                if isinstance(val, list):
                    return [str(s) for s in val if s]
                if isinstance(val, str):
                    # 尝试用分号或逗号拆分
                    if ";" in val:
                        return [s.strip() for s in val.split(";") if s.strip()]
                    if "," in val:
                        return [s.strip() for s in val.split(",") if s.strip()]
                    return [val.strip()]
        return []
#
# def _resolve_field(data: dict):
#     """返回一个函数，按优先级尝试多个 key 取值"""
#     def getter(*keys):
#         for k in keys:
#             val = data.get(k)
#             if val is not None and val != "":
#                 return str(val) if not isinstance(val, (list, dict)) else val
#         return ""
#     return getter
#
#
# def _resolve_skills(data: dict) -> list:
#     """从多种可能的 key 中提取技能列表"""
#     for key in ("skills", "tags", "skillLabel", "skillLabels", "skillNames", "skillTag", "skillTags", "skills_raw"):
#         val = data.get(key)
#         if val:
#             if isinstance(val, list):
#                 return [str(s) for s in val if s]
#             if isinstance(val, str):
#                 return [s.strip() for s in val.split(";") if s.strip()]
#     return []
