"""API 层全套测试：使用 FastAPI TestClient + 模拟 Parquet 数据

注意：测试前需要清理 _api_cache 并重置 AnalyzerRegistry。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.storage.cache import invalidate_cache
from src.analytics.registry import AnalyzerRegistry


@pytest.fixture(autouse=True)
def clear_caches():
    """每个测试前清理缓存和注册中心"""
    invalidate_cache()
    AnalyzerRegistry._analyzers.clear()
    yield


@pytest.fixture
def client(temp_parquet):
    """用临时 Parquet 文件启动 TestClient"""
    # 覆盖 engine 的 parquet_path
    import src.api.dashboard as dashboard_mod
    import src.api.analysis as analysis_mod
    import src.api.skills as skills_mod
    import src.api.evaluate as evaluate_mod

    from src.storage.engine import QueryEngine
    test_engine = QueryEngine(parquet_path=temp_parquet)

    dashboard_mod.engine = test_engine
    analysis_mod.engine = test_engine
    skills_mod.engine = test_engine
    evaluate_mod.engine = test_engine

    # 重置注册状态
    analysis_mod._registry_loaded = False
    skills_mod._registry_loaded = False

    with TestClient(app) as c:
        yield c


# ═══════════════════════════════════════
# 基础端点
# ═══════════════════════════════════════

class TestRootEndpoints:
    """根路径和健康检查"""

    def test_root(self, client):
        r = client.get("/")
        assert r.status_code == 200
        data = r.json()
        assert "message" in data
        assert "docs" in data

    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}


# ═══════════════════════════════════════
# 驾驶舱路由
# ═══════════════════════════════════════

class TestDashboard:
    """驾驶舱路由组测试"""

    def test_kpi(self, client):
        r = client.get("/dashboard/kpi")
        assert r.status_code == 200
        data = r.json()
        for key in ["total_jobs", "city_count", "company_count", "avg_salary", "median_salary"]:
            assert key in data, f"KPI 缺少字段: {key}"
        assert data["total_jobs"] > 0
        assert data["city_count"] > 0

    def test_city_heatmap(self, client):
        r = client.get("/dashboard/city-heatmap")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert "city" in data[0]
        assert "median_salary" in data[0]

    def test_industry_top_default(self, client):
        r = client.get("/dashboard/industry-top")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_industry_top_with_limit(self, client):
        r = client.get("/dashboard/industry-top?limit=3")
        assert r.status_code == 200
        assert len(r.json()) <= 3

    def test_industry_top_invalid_limit(self, client):
        r = client.get("/dashboard/industry-top?limit=0")
        assert r.status_code == 422  # FastAPI 校验错误

    def test_experience_salary(self, client):
        r = client.get("/dashboard/experience-salary")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_skill_wordcloud_default(self, client):
        r = client.get("/dashboard/skill-wordcloud")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            assert "skill" in data[0]
            assert "count" in data[0]

    def test_skill_wordcloud_with_limit(self, client):
        r = client.get("/dashboard/skill-wordcloud?limit=10")
        assert r.status_code == 200
        assert len(r.json()) <= 10

    def test_job_trend(self, client):
        r = client.get("/dashboard/job-trend")
        assert r.status_code == 200


# ═══════════════════════════════════════
# 分析路由
# ═══════════════════════════════════════

class TestAnalysis:
    """多维分析路由测试"""

    def test_list_modules(self, client):
        r = client.get("/analysis/modules")
        assert r.status_code == 200
        data = r.json()
        assert "modules" in data
        names = [m["name"] for m in data["modules"]]
        assert "city_salary" in names
        assert "industry_premium" in names
        assert "experience_value" in names
        assert "skill_network" in names
        assert "competition" in names

    def test_overview_no_filter(self, client):
        r = client.get("/analysis/overview")
        assert r.status_code == 200
        data = r.json()
        assert "total" in data
        assert data["total"] > 0
        assert "salary_distribution" in data
        assert "experience_scatter" in data
        assert "education_distribution" in data
        assert "company_size_box" in data

    def test_overview_with_city(self, client):
        r = client.get("/analysis/overview?city=北京")
        assert r.status_code == 200
        data = r.json()
        if data["total"] > 0:
            assert len(data["experience_scatter"]) > 0

    def test_overview_with_all_filters(self, client):
        r = client.get("/analysis/overview?city=北京&industry=互联网/IT&exp_min=2&exp_max=5&education=3")
        assert r.status_code == 200

    def test_overview_no_match(self, client):
        r = client.get("/analysis/overview?city=不存在")
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 0

    def test_run_module_city_salary(self, client):
        r = client.get("/analysis/city_salary")
        assert r.status_code == 200
        data = r.json()
        assert data["module"] == "city_salary"
        assert "city_rankings" in data["result"]

    def test_run_module_industry_premium(self, client):
        r = client.get("/analysis/industry_premium")
        assert r.status_code == 200
        data = r.json()
        assert "by_industry" in data["result"]

    def test_run_module_experience_value(self, client):
        r = client.get("/analysis/experience_value")
        assert r.status_code == 200
        data = r.json()
        assert "experience_curve" in data["result"]

    def test_run_module_competition(self, client):
        r = client.get("/analysis/competition")
        assert r.status_code == 200
        data = r.json()
        assert "city_job_competition" in data["result"]

    def test_run_module_skill_network(self, client):
        r = client.get("/analysis/skill_network")
        assert r.status_code == 200
        data = r.json()
        assert "nodes" in data["result"]

    def test_run_module_not_found(self, client):
        r = client.get("/analysis/nonexistent")
        assert r.status_code == 404

    def test_run_module_with_filters(self, client):
        r = client.get("/analysis/city_salary?city=北京")
        assert r.status_code == 200


# ═══════════════════════════════════════
# 技能路由
# ═══════════════════════════════════════

class TestSkills:
    """技能网络路由测试"""

    def test_skill_list(self, client):
        r = client.get("/skills/list")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            assert "skill" in data[0]
            assert "count" in data[0]

    def test_skill_list_with_min_freq(self, client):
        r = client.get("/skills/list?min_freq=10")
        assert r.status_code == 200

    def test_skill_hotness_default(self, client):
        r = client.get("/skills/hotness")
        assert r.status_code == 200

    def test_skill_hotness_with_limit(self, client):
        r = client.get("/skills/hotness?limit=10")
        assert r.status_code == 200
        assert len(r.json()) <= 10

    def test_skill_network(self, client):
        r = client.get("/skills/network")
        assert r.status_code == 200
        data = r.json()
        assert "nodes" in data
        assert "edges" in data
        assert "premiums" in data

    def test_skill_detail(self, client):
        """先获取技能列表，取第一个查询详情"""
        # 先获取列表
        list_r = client.get("/skills/list?min_freq=1")
        assert list_r.status_code == 200
        skills = list_r.json()
        if skills:
            skill_name = skills[0]["skill"]
            r = client.get(f"/skills/{skill_name}")
            assert r.status_code == 200
            data = r.json()
            assert data["skill"] == skill_name
            assert "count" in data
            assert "avg_salary" in data
            assert "median_salary" in data
            assert "top_cities" in data
            assert "top_co_occurring" in data

    def test_skill_detail_not_found(self, client):
        r = client.get("/skills/__nonexistent_skill__")
        assert r.status_code == 404


# ═══════════════════════════════════════
# 评估器路由
# ═══════════════════════════════════════

class TestEvaluate:
    """薪资评估器路由测试"""

    def test_evaluate_valid(self, client):
        r = client.post("/evaluate", json={
            "city": "北京",
            "title": "数据分析师",
            "experience_years": 5,
            "education_level": 4,
            "skills": ["Python", "SQL", "Tableau"],
        })
        assert r.status_code == 200
        data = r.json()
        assert "prediction" in data
        assert "market_position" in data
        assert "shap_data" in data
        assert "similar_jobs" in data

        pred = data["prediction"]
        assert "median" in pred
        assert "p20" in pred
        assert "p80" in pred
        assert pred["p20"] <= pred["median"] <= pred["p80"]

        pos = data["market_position"]
        assert "percentile" in pos
        assert "city_avg_salary" in pos
        assert "competitiveness_index" in pos
        assert "level" in pos

    def test_evaluate_invalid_city(self, client):
        r = client.post("/evaluate", json={
            "city": "不存在",
            "title": "工程师",
            "experience_years": 3,
            "education_level": 3,
            "skills": [],
        })
        assert r.status_code == 404

    def test_evaluate_negative_experience(self, client):
        r = client.post("/evaluate", json={
            "city": "北京",
            "title": "工程师",
            "experience_years": -1,
            "education_level": 3,
            "skills": [],
        })
        assert r.status_code == 422  # pydantic 校验

    def test_evaluate_education_out_of_range(self, client):
        r = client.post("/evaluate", json={
            "city": "北京",
            "title": "工程师",
            "experience_years": 3,
            "education_level": 6,
            "skills": [],
        })
        assert r.status_code == 422

    def test_evaluate_with_empty_skills(self, client):
        r = client.post("/evaluate", json={
            "city": "北京",
            "title": "工程师",
            "experience_years": 3,
            "education_level": 3,
            "skills": [],
        })
        assert r.status_code == 200
