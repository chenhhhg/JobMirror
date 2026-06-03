"""适配层测试：适配器 + 模拟数据生成器 + StandardJob 模型"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import csv

from src.adapter.models import StandardJob
from src.adapter.base import BaseAdapter
from src.adapter.wuyou_adapter import WuyouAdapter
from src.adapter.zhipin_adapter import ZhipinAdapter
from src.adapter.mock_generator import generate_mock_jobs, save_mock_to_csv


# ═══════════════════════════════════════
# StandardJob 数据类
# ═══════════════════════════════════════

class TestStandardJob:
    """StandardJob 数据类测试"""

    def test_create_job(self):
        job = StandardJob(title="Python开发", company="测试公司", city="北京")
        assert job.title == "Python开发"
        assert job.company == "测试公司"
        assert job.city == "北京"
        assert job.source == ""  # 默认值
        assert job.crawl_date is not None

    def test_to_dict(self):
        job = StandardJob(title="Java开发", company="A公司", city="上海", skills=["Java", "Spring"])
        d = job.to_dict()
        assert d["title"] == "Java开发"
        assert d["skills"] == ["Java", "Spring"]
        assert "crawl_date" in d

    def test_skills_default_factory(self):
        """skills 应该默认为空列表"""
        job = StandardJob(title="A", company="B", city="C")
        assert job.skills == []

    def test_full_fields(self):
        """包含所有近 20 个字段"""
        job = StandardJob(
            title="T", company="C", city="北京", district="海淀区",
            source="mock", source_url="http://example.com",
            salary_raw="15K-25K", salary_min_k=15.0, salary_max_k=25.0,
            industry="互联网/IT", industry_raw="互联网",
            company_size="100-499人", funding_stage="B轮",
            experience="3-5年", experience_years=4.0,
            education="本科", education_level=3,
            job_description="desc", skills=["Python"],
            publish_date="2026-03-01",
        )
        d = job.to_dict()
        assert d["district"] == "海淀区"
        assert d["salary_min_k"] == 15.0
        assert d["experience_years"] == 4.0
        assert d["education_level"] == 3
        assert d["publish_date"] == "2026-03-01"


# ═══════════════════════════════════════
# 适配器抽象基类
# ═══════════════════════════════════════

class TestBaseAdapter:
    """适配器抽象基类验证"""

    def test_abstract_cannot_instantiate(self):
        """不能直接实例化 BaseAdapter"""
        with pytest.raises(TypeError):
            BaseAdapter()

    def test_concrete_has_adapt(self):
        """具体适配器应有 adapt 方法"""
        assert hasattr(WuyouAdapter, "adapt")
        assert hasattr(ZhipinAdapter, "adapt")


# ═══════════════════════════════════════
# 前程无忧适配器
# ═══════════════════════════════════════

class TestWuyouAdapter:
    """前程无忧适配器测试"""

    @pytest.fixture
    def adapter(self):
        return WuyouAdapter()

    def test_adapt_api_fields(self, adapter):
        """API 字段名"""
        data = {
            "jobName": "Python开发",
            "companyName": "测试公司",
            "salary": "20K-30K",
            "cityName": "北京",
            "area": "海淀区",
            "degree": "本科",
            "experience": "3-5年",
            "companyType": "互联网",
            "companySize": "100-499人",
            "brandStage": "B轮",
            "skills": ["Java", "Spring"],
        }
        job = adapter.adapt(data)
        assert job.title == "Python开发"
        assert job.company == "测试公司"
        assert job.city == "北京"
        assert job.salary_raw == "20K-30K"
        assert job.education == "本科"
        assert job.experience == "3-5年"
        assert job.industry_raw == "互联网"
        assert job.company_size == "100-499人"
        assert job.funding_stage == "B轮"
        assert "Java" in job.skills
        assert "Spring" in job.skills
        assert job.source == "wuyou"

    def test_adapt_old_fields(self, adapter):
        """旧版字段名兼容"""
        data = {
            "title": "Java开发",
            "company": "旧公司",
            "salary_raw": "15K-25K",
            "city": "上海",
            "experience": "1-3年",
            "education": "本科",
        }
        job = adapter.adapt(data)
        assert job.title == "Java开发"
        assert job.company == "旧公司"
        assert job.salary_raw == "15K-25K"
        assert job.city == "上海"
        assert job.experience == "1-3年"
        assert job.education == "本科"

    def test_adapt_missing_fields(self, adapter):
        """缺失字段应返回空串"""
        job = adapter.adapt({})
        assert job.title == ""
        assert job.company == ""
        assert job.city == ""

    def test_adapt_skills_as_string(self, adapter):
        """技能为字符串时应正确拆分"""
        data = {
            "jobName": "Java开发",
            "skills": "Java;Spring;MySQL",
        }
        job = adapter.adapt(data)
        assert job.skills == ["Java", "Spring", "MySQL"]

    def test_clean_city_multi_level(self, adapter):
        """城市字段应去除多级区域"""
        data = {"jobName": "A", "companyName": "B", "cityName": "北京-朝阳区"}
        job = adapter.adapt(data)
        assert job.city == "北京"

    def test_adapt_batch(self, adapter):
        """批量适配（WuyouAdapter 没有继承 BaseAdapter，需手动实现）"""
        data_list = [
            {"jobName": "A", "companyName": "C1", "cityName": "北京"},
            {"jobName": "B", "companyName": "C2", "cityName": "上海"},
        ]
        jobs = [adapter.adapt(d) for d in data_list]
        assert len(jobs) == 2
        assert jobs[0].title == "A"
        assert jobs[1].title == "B"

    def test_skills_comma_split(self, adapter):
        """逗号分隔的技能"""
        data = {"jobName": "A", "skills": "Python,Java,Go"}
        job = adapter.adapt(data)
        assert "Python" in job.skills
        assert "Java" in job.skills


# ═══════════════════════════════════════
# BOSS 直聘适配器
# ═══════════════════════════════════════

class TestZhipinAdapter:
    """BOSS 直聘适配器测试"""

    @pytest.fixture
    def adapter(self):
        return ZhipinAdapter()

    def test_adapt_api_fields(self, adapter):
        data = {
            "jobName": "数据分析师",
            "companyName": "数据科技",
            "salary": "20K-30K",
            "cityName": "上海·浦东新区",
            "degree": "本科",
            "experience": "3-5年",
            "industry_field": "互联网",
            "brandScale": "100-499人",
            "brandStage": "B轮",
            "skillLabels": ["Python", "SQL", "Tableau"],
        }
        job = adapter.adapt(data)
        assert job.title == "数据分析师"
        assert job.company == "数据科技"
        assert job.city == "上海"
        assert job.district == "浦东新区"
        assert job.salary_raw == "20K-30K"
        assert job.education == "本科"
        assert job.experience == "3-5年"
        assert job.skills == ["Python", "SQL", "Tableau"]
        assert job.source == "zhipin"

    def test_adapt_old_fields(self, adapter):
        data = {
            "title": "算法工程师",
            "company": "AI科技",
            "salary_raw": "30K-50K",
            "city": "杭州·西湖区",
            "experience": "5-10年",
            "education": "硕士",
            "skills": ["PyTorch", "TensorFlow"],
        }
        job = adapter.adapt(data)
        assert job.title == "算法工程师"
        assert job.company == "AI科技"
        assert job.salary_raw == "30K-50K"
        assert job.city == "杭州"
        assert job.district == "西湖区"
        assert job.experience == "5-10年"
        assert job.education == "硕士"
        assert "PyTorch" in job.skills

    def test_adapt_empty(self, adapter):
        job = adapter.adapt({})
        assert job.title == ""
        assert job.company == ""
        assert job.city == ""

    def test_skills_list_variants(self, adapter):
        """多种技能字段名"""
        data = {"title": "A", "company": "B", "skillNames": ["X", "Y"]}
        job = adapter.adapt(data)
        assert job.skills == ["X", "Y"]

    def test_adapt_batch(self, adapter):
        data_list = [
            {"title": "A", "company": "C1", "city": "北京"},
            {"title": "B", "company": "C2", "city": "上海"},
        ]
        jobs = adapter.adapt_batch(data_list)
        assert len(jobs) == 2


# ═══════════════════════════════════════
# 模拟数据生成器
# ═══════════════════════════════════════

class TestMockGenerator:
    """模拟数据生成器测试"""

    def test_generate_count(self):
        jobs = generate_mock_jobs(count=500, seed=42)
        assert len(jobs) == 500

    def test_generate_reproducibility(self):
        """相同 seed 应生成相同数据"""
        jobs1 = generate_mock_jobs(count=50, seed=42)
        jobs2 = generate_mock_jobs(count=50, seed=42)
        for j1, j2 in zip(jobs1, jobs2):
            assert j1.title == j2.title
            assert j1.company == j2.company
            assert j1.city == j2.city
            assert j1.salary_min_k == j2.salary_min_k

    def test_generate_different_seed(self):
        """不同 seed 应生成不同数据"""
        jobs1 = generate_mock_jobs(count=50, seed=42)
        jobs2 = generate_mock_jobs(count=50, seed=99)
        # 大概率第一个职位不同
        assert (jobs1[0].title != jobs2[0].title or
                jobs1[0].company != jobs2[0].company)

    def test_fields_populated(self):
        """生成的每条记录应包含所有必需字段"""
        jobs = generate_mock_jobs(count=10, seed=42)
        for job in jobs:
            assert job.title, "title 不能为空"
            assert job.company, "company 不能为空"
            assert job.city, "city 不能为空"
            assert job.salary_raw, "salary_raw 不能为空"
            assert job.salary_min_k is not None, "salary_min_k 不能为 None"
            assert job.salary_max_k is not None, "salary_max_k 不能为 None"
            assert job.experience, "experience 不能为空"
            assert job.education, "education 不能为空"
            assert len(job.skills) > 0, "skills 不能为空"
            assert job.industry_raw, "industry_raw 不能为空"
            assert job.company_size, "company_size 不能为空"
            assert job.funding_stage, "funding_stage 不能为空"
            assert job.job_description, "job_description 不能为空"
            assert job.publish_date, "publish_date 不能为空"

    def test_cities_distribution(self):
        """应覆盖 ~15 个城市"""
        from src.adapter.mock_generator import CITIES
        jobs = generate_mock_jobs(count=500, seed=42)
        cities_in_data = set(j.city for j in jobs)
        for c in CITIES:
            assert c in cities_in_data, f"缺少城市: {c}"
        assert len(cities_in_data) >= 15

    def test_salary_reasonable(self):
        """薪资应在合理范围内"""
        jobs = generate_mock_jobs(count=500, seed=42)
        for job in jobs:
            assert 3 <= job.salary_min_k <= 80, f"薪资下限异常: {job.salary_min_k}"
            assert job.salary_max_k >= job.salary_min_k, "薪资上限应 >= 下限"

    def test_save_to_csv(self, tmp_path):
        """保存 CSV 应成功"""
        jobs = generate_mock_jobs(count=10, seed=42)
        path = os.path.join(tmp_path, "test_mock.csv")
        save_mock_to_csv(jobs, filepath=path)
        assert os.path.exists(path)
        # 验证 CSV 内容
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            assert len(rows) == 10
