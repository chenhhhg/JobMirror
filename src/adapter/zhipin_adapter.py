"""BOSS 直聘数据适配器：将原始 dict 转换为 StandardJob"""

from src.adapter.models import StandardJob
from src.adapter.base import BaseAdapter


class ZhipinAdapter(BaseAdapter):
    """BOSS直聘适配器（兼容 API JSON 和旧版 DOM 字段名）"""

    def adapt(self, raw_data: dict) -> StandardJob:
        r = _resolve_field(raw_data)

        return StandardJob(
            title=r("title", "jobName", "positionName", "jobname"),
            company=r("company", "companyName", "brandName", "companyname"),
            city=self._clean_city(r("city", "cityName", "workCity", "workCityName")),
            district=self._extract_district(r("city", "cityName", "workCity", "workCityName")),
            source="zhipin",
            source_url=r("source_url", "jobDetailUrl", "jobUrl", "link"),
            salary_raw=r("salary_raw", "salary", "salaryDesc", "provideSalary", "salaryRange"),
            salary_min_k=None,
            salary_max_k=None,
            industry="",
            industry_raw=r("industry_raw", "companyType", "industry", "industryType", "industryName", "industry_field"),
            company_size=r("company_size", "companySize", "scale", "brandScale", "brandScaleName", "scaleName", "peopleCount"),
            funding_stage=r("funding_stage", "brandStage", "brandStageName", "fundingStage", "financeStage", "stageName"),
            experience=r("experience", "workExperience", "workYear", "exp", "requireExperience", "jobExperience"),
            experience_years=None,
            education=r("education", "degree", "educationLevel", "eduLevel", "requireDegree"),
            education_level=None,
            job_description=r("job_description", "jobDesc", "jobDescription", "job_desc", "description", "detail"),
            skills=_resolve_skills(raw_data),
            publish_date=r("publish_date", "publishDate", "updatedDate", "updateDate", "pubDate", "updated_date"),
        )

    @staticmethod
    def _clean_city(city_raw: str) -> str:
        if not city_raw:
            return ""
        return city_raw.split("·")[0].strip()

    @staticmethod
    def _extract_district(city_raw: str) -> str:
        if not city_raw:
            return ""
        parts = city_raw.split("·")
        return parts[1].strip() if len(parts) > 1 else ""


def _resolve_field(data: dict):
    """返回一个函数，按优先级尝试多个 key 取值"""
    def getter(*keys):
        for k in keys:
            val = data.get(k)
            if val is not None and val != "":
                return str(val) if not isinstance(val, (list, dict)) else val
        return ""
    return getter


def _resolve_skills(data: dict) -> list:
    """从多种可能的 key 中提取技能列表"""
    for key in ("skills", "tags", "skillLabel", "skillLabels", "skillNames", "skillTag", "skillTags", "skills_raw", "skillLables"):
        val = data.get(key)
        if val:
            if isinstance(val, list):
                return [str(s) for s in val if s]
            if isinstance(val, str):
                return [s.strip() for s in val.split(";") if s.strip()]
    return []
