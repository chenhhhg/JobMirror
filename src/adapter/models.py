from dataclasses import dataclass, field, asdict
from typing import Optional, List
from datetime import datetime


@dataclass
class StandardJob:
    """统一职位数据模型，所有数据源适配后转换为该类型"""

    # 核心标识
    title: str                          # 职位标题
    company: str                        # 公司名称
    city: str                           # 城市
    district: Optional[str] = None      # 区/县
    source: str = ""                    # 数据来源（wuyou / zhipin / mock）
    source_url: str = ""                # 原始URL

    # 薪资字段（原文 + 解析后数值）
    salary_raw: str = ""                # 薪资原文，如"15K-25K"、"10万/年"
    salary_min_k: Optional[float] = None   # 月薪下限（K）
    salary_max_k: Optional[float] = None   # 月薪上限（K）

    # 职位属性
    industry: str = ""                  # 行业类别（标准化后）
    industry_raw: str = ""              # 行业原文
    company_size: str = ""              # 公司规模，如"100-499人"
    funding_stage: str = ""             # 融资阶段，如"B轮"

    # 任职要求
    experience: str = ""                # 经验要求原文，如"3-5年"
    experience_years: Optional[float] = None  # 经验年数中值
    education: str = ""                 # 学历要求原文
    education_level: Optional[int] = None    # 学历等级（1-5）

    # 技能与描述
    job_description: str = ""           # 职位描述原文
    skills: List[str] = field(default_factory=list)  # 技能标签列表

    # 元信息
    publish_date: Optional[str] = None  # 发布日期
    crawl_date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "StandardJob":
        """从字典反序列化为 StandardJob（兼容清洗前后字段）"""
        skills = d.get("skills", [])
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.split(";") if s.strip()]
        elif not isinstance(skills, list):
            skills = []

        return StandardJob(
            title=d.get("title", ""),
            company=d.get("company", ""),
            city=d.get("city", ""),
            district=d.get("district") or None,
            source=d.get("source", ""),
            source_url=d.get("source_url", ""),
            salary_raw=d.get("salary_raw", ""),
            salary_min_k=d.get("salary_min_k") or d.get("salary_min"),
            salary_max_k=d.get("salary_max_k") or d.get("salary_max"),
            industry=d.get("industry", ""),
            industry_raw=d.get("industry_raw", ""),
            company_size=d.get("company_size", ""),
            funding_stage=d.get("funding_stage", ""),
            experience=d.get("experience", ""),
            experience_years=d.get("experience_years"),
            education=d.get("education", ""),
            education_level=d.get("education_level"),
            job_description=d.get("job_description", ""),
            skills=skills,
            publish_date=d.get("publish_date") or d.get("updatedDate"),
        )
