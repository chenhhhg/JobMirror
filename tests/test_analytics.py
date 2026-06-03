"""分析层全面测试：所有 5 个分析模块 + 注册中心"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd

from src.analytics.registry import AnalyzerRegistry


# ═══════════════════════════════════════
# 注册中心测试
# ═══════════════════════════════════════

class TestAnalyzerRegistry:
    """注册中心测试"""

    def test_discover_all_modules(self):
        """自动发现所有模块"""
        registry = AnalyzerRegistry.discover("src.analytics")
        module_names = list(registry.keys())
        assert "city_salary" in module_names
        assert "industry_premium" in module_names
        assert "experience_value" in module_names
        assert "skill_network" in module_names
        assert "competition" in module_names
        assert len(registry) >= 5

    def test_list_modules_metadata(self):
        """模块元数据包含必需字段"""
        AnalyzerRegistry.discover("src.analytics")
        modules = AnalyzerRegistry.list_modules()
        for m in modules:
            assert "name" in m
            assert "required_fields" in m
            assert "output_schema" in m
            assert isinstance(m["required_fields"], list)
            assert isinstance(m["output_schema"], dict)

    def test_get_and_get_all(self):
        AnalyzerRegistry.discover("src.analytics")
        analyzer = AnalyzerRegistry.get("city_salary")
        assert analyzer is not None
        assert analyzer.name == "city_salary"

        all_a = AnalyzerRegistry.get_all()
        assert len(all_a) >= 5

    def test_get_nonexistent(self):
        AnalyzerRegistry.discover("src.analytics")
        with pytest.raises(KeyError):
            AnalyzerRegistry.get("nonexistent_module")


# ═══════════════════════════════════════
# 2. 城市薪资梯度
# ═══════════════════════════════════════

class TestCitySalaryAnalyzer:
    """城市薪资梯度模块测试"""

    @pytest.fixture(autouse=True)
    def setup(self):
        AnalyzerRegistry.discover("src.analytics")
        self.analyzer = AnalyzerRegistry.get("city_salary")

    def test_required_fields(self):
        assert "city" in self.analyzer.required_fields()
        assert "salary_min_k" in self.analyzer.required_fields()

    def test_output_schema(self):
        schema = self.analyzer.output_schema()
        assert "city_rankings" in schema["properties"]
        assert "pairwise_comparisons" in schema["properties"]

    def test_analyze_with_data(self, mock_df_500):
        """正常数据测试"""
        result = self.analyzer.analyze(mock_df_500)
        rankings = result["city_rankings"]
        assert len(rankings) > 0
        assert "city" in rankings[0]
        assert "median_salary" in rankings[0]
        assert "mean_salary" in rankings[0]
        assert "count" in rankings[0]
        # 按中位数降序排列
        medians = [r["median_salary"] for r in rankings]
        assert medians == sorted(medians, reverse=True)

    def test_pairwise_comparisons(self, mock_df_500):
        """两两比较应有结果"""
        result = self.analyzer.analyze(mock_df_500)
        comparisons = result["pairwise_comparisons"]
        assert len(comparisons) > 0
        c = comparisons[0]
        assert "city_a" in c
        assert "city_b" in c
        assert "p_value_raw" in c
        assert "p_value_corrected" in c
        assert "significant" in c

    def test_empty_data(self):
        """空数据（有正确列名但无行）测试"""
        result = self.analyzer.analyze(pd.DataFrame({"city": pd.Series([], dtype=str), "salary_min_k": pd.Series([], dtype=float)}))
        assert result["city_rankings"] == []
        assert result["pairwise_comparisons"] == []

    def test_missing_columns(self):
        """缺少必需字段时应抛出 KeyError（因为 analyzer 明确声明了 required_fields）"""
        df = pd.DataFrame({"wrong_col": [1, 2, 3]})
        with pytest.raises(KeyError):
            self.analyzer.analyze(df)


# ═══════════════════════════════════════
# 3. 行业与公司属性溢价
# ═══════════════════════════════════════

class TestIndustryPremiumAnalyzer:
    """行业溢价模块测试"""

    @pytest.fixture(autouse=True)
    def setup(self):
        AnalyzerRegistry.discover("src.analytics")
        self.analyzer = AnalyzerRegistry.get("industry_premium")

    def test_required_fields(self):
        fields = self.analyzer.required_fields()
        assert "industry" in fields

    def test_analyze_with_data(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        assert "by_industry" in result
        assert "by_company_size" in result
        assert "by_funding_stage" in result

        # 行业分组
        by_industry = result["by_industry"]
        assert len(by_industry) > 0
        assert "group" in by_industry[0]
        assert "median_salary" in by_industry[0]
        assert "count" in by_industry[0]

        # 按中位数降序排列
        medians = [r["median_salary"] for r in by_industry]
        assert medians == sorted(medians, reverse=True)

    def test_empty_data(self):
        result = self.analyzer.analyze(pd.DataFrame({"industry": pd.Series([], dtype=str), "salary_min_k": pd.Series([], dtype=float), "company_size": pd.Series([], dtype=str), "funding_stage": pd.Series([], dtype=str)}))
        assert result["by_industry"] == []
        assert result["by_company_size"] == []


# ═══════════════════════════════════════
# 4. 经验与学历边际价值
# ═══════════════════════════════════════

class TestExperienceValueAnalyzer:
    """经验-学历边际价值模块测试"""

    @pytest.fixture(autouse=True)
    def setup(self):
        AnalyzerRegistry.discover("src.analytics")
        self.analyzer = AnalyzerRegistry.get("experience_value")

    def test_required_fields(self):
        fields = self.analyzer.required_fields()
        assert "experience_years" in fields
        assert "education_level" in fields
        assert "salary_min_k" in fields

    def test_experience_curve(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        curve = result["experience_curve"]
        assert len(curve) > 0
        assert "experience_years" in curve[0]
        assert "median_salary" in curve[0]
        assert "count" in curve[0]
        # 验证拟合值存在
        assert "fitted" in curve[0]

    def test_education_marginal(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        marginal = result["education_marginal"]
        assert len(marginal) > 0
        assert "education_level" in marginal[0]
        assert "education_label" in marginal[0]
        assert "median_salary" in marginal[0]
        assert "marginal_effect" in marginal[0]
        assert "marginal_pct" in marginal[0]

    def test_empty_data(self):
        result = self.analyzer.analyze(pd.DataFrame({"experience_years": pd.Series([], dtype=float), "education_level": pd.Series([], dtype=int), "salary_min_k": pd.Series([], dtype=float)}))
        assert result["experience_curve"] == []
        assert result["education_marginal"] == []


# ═══════════════════════════════════════
# 5. 技能需求网络与溢价
# ═══════════════════════════════════════

class TestSkillNetworkAnalyzer:
    """技能网络模块测试"""

    @pytest.fixture(autouse=True)
    def setup(self):
        AnalyzerRegistry.discover("src.analytics")
        self.analyzer = AnalyzerRegistry.get("skill_network")

    def test_required_fields(self):
        fields = self.analyzer.required_fields()
        assert "skills" in fields
        assert "salary_min_k" in fields

    def test_nodes_and_edges(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        nodes = result["nodes"]
        edges = result["edges"]
        assert len(nodes) > 0
        assert "name" in nodes[0]
        assert "frequency" in nodes[0]
        assert "avg_salary" in nodes[0]
        assert "category" in nodes[0]
        # 边可能为空（如果共现不够）
        # 但如果有多个技能，应该有一些边
        assert isinstance(edges, list)

    def test_premiums(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        premiums = result["premiums"]
        # 溢价可能在 sklearn 不可用时返回空
        assert isinstance(premiums, list)
        if premiums:
            assert "skill" in premiums[0]
            assert "coef" in premiums[0]
            assert "frequency" in premiums[0]

    def test_empty_data(self):
        result = self.analyzer.analyze(pd.DataFrame({"skills": pd.Series([], dtype=str), "salary_min_k": pd.Series([], dtype=float), "city": pd.Series([], dtype=str), "industry": pd.Series([], dtype=str), "experience_years": pd.Series([], dtype=float), "education_level": pd.Series([], dtype=int)}))
        assert result["nodes"] == []
        assert result["edges"] == []
        assert result["premiums"] == []


# ═══════════════════════════════════════
# 6. 岗位竞争度指数
# ═══════════════════════════════════════

class TestCompetitionAnalyzer:
    """竞争度模块测试"""

    @pytest.fixture(autouse=True)
    def setup(self):
        AnalyzerRegistry.discover("src.analytics")
        self.analyzer = AnalyzerRegistry.get("competition")

    def test_required_fields(self):
        fields = self.analyzer.required_fields()
        assert "city" in fields
        assert "title" in fields

    def test_analyze_with_data(self, mock_df_500):
        result = self.analyzer.analyze(mock_df_500)
        competitions = result["city_job_competition"]
        assert len(competitions) > 0
        c = competitions[0]
        assert "city" in c
        assert "title" in c
        assert "R" in c
        assert "supply_level" in c
        assert "detail" in c
        assert "disclaimer" in result

    def test_supply_level_values(self, mock_df_500):
        """分级应为预定义值之一"""
        valid_levels = {"极度稀缺", "供不应求", "供需均衡", "供给充足"}
        result = self.analyzer.analyze(mock_df_500)
        for c in result["city_job_competition"]:
            assert c["supply_level"] in valid_levels, f"未知级别: {c['supply_level']}"

    def test_empty_data(self):
        result = self.analyzer.analyze(pd.DataFrame({"city": pd.Series([], dtype=str), "title": pd.Series([], dtype=str)}))
        assert result["city_job_competition"] == []
        assert "disclaimer" in result
