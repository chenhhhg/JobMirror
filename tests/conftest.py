"""pytest 共享 fixtures"""

import sys
import os
import json
import tempfile
import pandas as pd
from typing import List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from src.adapter.models import StandardJob
from src.adapter.mock_generator import generate_mock_jobs


@pytest.fixture(scope="session")
def skill_vocab_path() -> str:
    """技能词库路径"""
    return os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "skill_vocab.json"))


@pytest.fixture(scope="session")
def mock_jobs_500() -> List[StandardJob]:
    """500 条模拟职位数据"""
    return generate_mock_jobs(count=500, seed=42)


@pytest.fixture(scope="session")
def mock_jobs_50() -> List[StandardJob]:
    """50 条模拟职位数据（快速测试用）"""
    return generate_mock_jobs(count=50, seed=123)


@pytest.fixture(scope="function")
def temp_parquet(tmp_path_factory, mock_jobs_500) -> str:
    """临时 Parquet 文件（已清洗的基本 data）"""
    import pandas as pd
    from src.cleaning.salary_parser import parse_salary
    from src.cleaning.mapper import map_experience, map_education, map_industry
    from src.cleaning.skill_extractor import SkillExtractor

    tmpdir = tmp_path_factory.mktemp("data")
    vocab_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "skill_vocab.json"))
    extractor = SkillExtractor(vocab_path)

    records = []
    for job in mock_jobs_500:
        min_k, max_k = parse_salary(job.salary_raw)
        d = job.to_dict()
        d["salary_min_k"] = min_k
        d["salary_max_k"] = max_k
        d["experience_years"] = map_experience(job.experience)
        d["education_level"] = map_education(job.education)
        d["industry"] = map_industry(job.industry_raw)
        d["skills"] = ";".join(extractor.extract_from_job(job.title, job.job_description))
        d["source_url"] = ""
        d["district"] = d.get("district", "") or ""
        records.append(d)

    df = pd.DataFrame(records)
    path = os.path.join(tmpdir, "cleaned_data.parquet")
    df.to_parquet(path, index=False)
    return path


@pytest.fixture(scope="session")
def mock_df_500(mock_jobs_500):
    """DataFrame 格式的模拟数据（带解析后的字段）"""
    import pandas as pd
    from src.cleaning.salary_parser import parse_salary
    from src.cleaning.mapper import map_experience, map_education, map_industry
    from src.cleaning.skill_extractor import SkillExtractor

    vocab_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "skill_vocab.json"))
    extractor = SkillExtractor(vocab_path)

    records = []
    for job in mock_jobs_500:
        min_k, max_k = parse_salary(job.salary_raw)
        d = job.to_dict()
        d["salary_min_k"] = min_k
        d["salary_max_k"] = max_k
        d["experience_years"] = map_experience(job.experience)
        d["education_level"] = map_education(job.education)
        d["industry"] = map_industry(job.industry_raw)
        d["skills"] = ";".join(extractor.extract_from_job(job.title, job.job_description))
        records.append(d)
    return pd.DataFrame(records)
