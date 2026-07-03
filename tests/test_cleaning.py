"""清洗层单元测试"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd
from typing import Tuple

from src.cleaning.salary_parser import parse_salary, batch_parse
from src.cleaning.mapper import map_experience, map_education, map_industry
from src.cleaning.deduplicator import deduplicate
from src.cleaning.outlier_filter import filter_by_hard_limit, filter_by_iqr
from src.cleaning.skill_extractor import SkillExtractor
from src.cleaning.pipeline import CleaningPipeline
from src.adapter.models import StandardJob


# ═══════════════════════════════════════
# 1. 薪资解析
# ═══════════════════════════════════════

class TestSalaryParser:
    """薪资解析模块全面测试"""

    @pytest.mark.parametrize("raw,expected", [
        ("15K-25K", (15.0, 25.0)),
        ("15k-25k", (15.0, 25.0)),
        ("15K-25K·14薪", (15.0, 25.0)),
        ("10K-20K", (10.0, 20.0)),
        ("1.5万-2.5万/月", (15.0, 25.0)),
        ("2万-3万/月", (20.0, 30.0)),
        ("15万-25万/年", (12.5, 20.8)),
        ("10万-15万/年", (8.3, 12.5)),
        ("15000-25000元/月", (15.0, 25.0)),
        ("8000-12000元/月", (8.0, 12.0)),
        ("15-25万", (12.5, 20.8)),
        ("10K", (10.0, 10.0)),
        ("5千/月", (5.0, 5.0)),
        # 边界
        ("3K-5K", (3.0, 5.0)),
        ("80K-100K", (80.0, 100.0)),
    ])
    def test_parse_valid(self, raw: str, expected: Tuple[float, float]):
        lo, hi = parse_salary(raw)
        assert lo is not None and hi is not None
        assert abs(lo - expected[0]) < 0.2, f"{raw} → 下限 {lo} ≠ {expected[0]}"
        assert abs(hi - expected[1]) < 0.2, f"{raw} → 上限 {hi} ≠ {expected[1]}"

    @pytest.mark.parametrize("raw", [
        "面议", "面谈", "薪资面议", "", None,
        "按项目结算", "实习", "无",
    ])
    def test_parse_invalid(self, raw: str):
        lo, hi = parse_salary(raw)
        assert lo is None and hi is None, f"{raw} → 应返回 (None, None)，实际 ({lo}, {hi})"

    def test_batch_parse(self):
        class MockJob:
            def __init__(self, raw):
                self.salary_raw = raw
        jobs = [MockJob("15K-25K"), MockJob("面议"), MockJob("10K")]
        results = batch_parse(jobs)
        assert len(results) == 3
        assert results[0] == (15.0, 25.0)
        assert results[1] == (None, None)
        assert results[2] == (10.0, 10.0)

    def test_batch_parse_dict(self):
        jobs = [{"salary_raw": "15K-25K"}, {"salary_raw": "面议"}]
        results = batch_parse(jobs)
        assert len(results) == 2
        assert results[0] == (15.0, 25.0)
        assert results[1] == (None, None)

    def test_edge_cases(self):
        """边缘情况测试"""
        # 无空格变体
        assert parse_salary("10K-20K") == (10.0, 20.0)
        # 不同连接线
        assert parse_salary("10K–20K") == (10.0, 20.0)
        assert parse_salary("10K—20K") == (10.0, 20.0)
        assert parse_salary("10K至20K") == (10.0, 20.0)
        assert parse_salary("10K到20K") == (10.0, 20.0)
        # 纯数字异常
        lo, hi = parse_salary("abc")
        assert lo is None and hi is None


# ═══════════════════════════════════════
# 1.5 城市字段标准化
# ═══════════════════════════════════════

class TestCityNormalizer:
    """城市标准化模块测试"""

    # 导入函数
    from src.cleaning.city_normalizer import normalize_city

    @pytest.mark.parametrize("raw,expected", [
        # 目标城市
        ("北京", "北京"),
        ("上海", "上海"),
        ("广州", "广州"),
        ("深圳", "深圳"),
        ("杭州", "杭州"),
        # 带区域后缀
        ("北京-朝阳区", "北京"),
        ("上海·浦东新区", "上海"),
        ("广州·天河区", "广州"),
        ("深圳-南山区", "深圳"),
        # 已知非目标城市
        ("合肥", "其他"),
        ("昆明", "其他"),
        ("太原", "其他"),
        ("厦门", "其他"),
        ("青岛", "其他"),
        # 未知城市
        ("", "未知"),
        (None, "未知"),
        ("  ", "未知"),
        ("未知城市名", "其他"),
        # 边界情况
        ("西安", "西安"),
        ("西安·长安区", "西安"),
        ("长沙", "长沙"),
        ("郑州", "郑州"),
        ("东莞", "东莞"),
    ])
    def test_normalize_city(self, raw, expected):
        from src.cleaning.city_normalizer import normalize_city
        assert normalize_city(raw) == expected


# ═══════════════════════════════════════
# 2. 经验/学历/行业映射
# ═══════════════════════════════════════

class TestMapper:
    """映射模块全面测试"""

    # ── 经验映射 ──

    @pytest.mark.parametrize("text,expected", [
        ("应届", 0), ("在校生", 0), ("实习", 0),
        ("1年以下", 0.5),
        ("1-3年", 2), ("1~3年", 2), ("1–3年", 2), ("1—3年", 2),
        ("1-5年", 3),
        ("3-5年", 4), ("3~5年", 4),
        ("3-7年", 5),
        ("5-10年", 7.5),
        ("10年以上", 10), ("10年及以上", 10), ("10年+", 10),
        ("5年以上", 6), ("5年及以上", 6),
        ("3年以上", 4),
        ("1年以上", 1.5),
        ("经验不限", 0), ("无经验", 0), ("无需经验", 0),
    ])
    def test_map_experience(self, text: str, expected: float):
        assert map_experience(text) == expected

    @pytest.mark.parametrize("text", [
        "", None, "未知要求",
    ])
    def test_map_experience_invalid(self, text):
        assert map_experience(text) is None

    # ── 学历映射 ──

    @pytest.mark.parametrize("text,expected", [
        ("博士", 5),
        ("硕士", 4), ("研究生", 4),
        ("本科", 3), ("学士", 3),
        ("大专", 2), ("专科", 2),
        ("高中", 1), ("中专", 1), ("中技", 1),
        ("学历不限", None),
    ])
    def test_map_education(self, text: str, expected):
        assert map_education(text) == expected

    @pytest.mark.parametrize("text", [
        "", None,
    ])
    def test_map_education_invalid(self, text):
        assert map_education(text) is None

    # ── 行业映射 ──

    @pytest.mark.parametrize("raw,expected_category", [
        ("互联网", "互联网/IT"),
        ("IT服务", "互联网/IT"),
        ("软件", "互联网/IT"),
        ("计算机", "互联网/IT"),
        ("科技", "互联网/IT"),
        ("数据", "互联网/IT"),
        ("人工智能", "互联网/IT"),
        ("云计算", "互联网/IT"),
        ("电商", "互联网/IT"),
        ("网络", "互联网/IT"),
        ("游戏", "互联网/IT"),
        ("通信", "互联网/IT"),
        ("物联网", "互联网/IT"),
        ("区块链", "互联网/IT"),
        ("金融", "金融"),
        ("银行", "金融"),
        ("证券", "金融"),
        ("保险", "金融"),
        ("教育", "教育/培训"),
        ("培训", "教育/培训"),
        ("医院", "医疗/健康"),
        ("医药", "医疗/健康"),
        ("制造", "制造业"),
        ("工厂", "制造业"),
        ("房地产", "房地产/建筑"),
        ("建筑", "房地产/建筑"),
        ("广告", "传媒/广告"),
        ("媒体", "传媒/广告"),
        ("零售", "消费/生活服务"),
        ("餐饮", "消费/生活服务"),
    ])
    def test_map_industry(self, raw: str, expected_category: str):
        assert map_industry(raw) == expected_category

    def test_map_industry_unknown(self):
        """未覆盖行业：空/None 返回'其他'，未知原文返回自身"""
        assert map_industry("航空航天") == "航空航天"  # 未匹配返回原文
        assert map_industry("") == "其他"
        assert map_industry(None) == "其他"

    def test_map_industry_case_insensitive(self):
        """行业映射大小写不敏感"""
        assert map_industry("IT") == "互联网/IT"
        assert map_industry("it") == "互联网/IT"


# ═══════════════════════════════════════
# 3. 去重
# ═══════════════════════════════════════

class TestDeduplicator:
    """去重模块测试"""

    def test_deduplicate_dataclass(self):
        jobs = [
            StandardJob(title="Python开发", company="A公司", city="北京", publish_date="2026-03-01"),
            StandardJob(title="Python开发", company="A公司", city="北京", publish_date="2026-03-15"),  # 更新
            StandardJob(title="Java开发", company="B公司", city="上海", publish_date="2026-03-10"),
        ]
        result = deduplicate(jobs)
        assert len(result) == 2  # 前两条去重合并为1条
        # 保留 publish_date 更新的
        py_jobs = [j for j in result if j.title == "Python开发"]
        assert len(py_jobs) == 1
        assert py_jobs[0].publish_date == "2026-03-15"

    def test_deduplicate_dict(self):
        jobs = [
            {"title": "Python开发", "company": "A公司", "city": "北京", "publish_date": "2026-03-01"},
            {"title": "Python开发", "company": "A公司", "city": "北京", "publish_date": "2026-03-15"},
            {"title": "Java开发", "company": "B公司", "city": "上海", "publish_date": "2026-03-10"},
        ]
        result = deduplicate(jobs)
        assert len(result) == 2

    def test_deduplicate_no_dupes(self):
        jobs = [
            StandardJob(title="A", company="C1", city="北京"),
            StandardJob(title="B", company="C2", city="上海"),
            StandardJob(title="C", company="C3", city="广州"),
        ]
        result = deduplicate(jobs)
        assert len(result) == 3

    def test_deduplicate_empty(self):
        assert deduplicate([]) == []

    def test_deduplicate_same_date(self):
        """同日期时保留较晚出现的那条"""
        j1 = StandardJob(title="Python", company="A", city="北京", publish_date="2026-03-01")
        j2 = StandardJob(title="Python", company="A", city="北京", publish_date="2026-03-01")
        result = deduplicate([j1, j2])
        assert len(result) == 1


# ═══════════════════════════════════════
# 4. 异常值过滤
# ═══════════════════════════════════════

class TestOutlierFilter:
    """异常值过滤模块测试"""

    def test_hard_limit_normal(self):
        jobs = [
            StandardJob(title="A", company="C", city="北京", salary_min_k=10.0, salary_max_k=20.0),
            StandardJob(title="B", company="C", city="上海", salary_min_k=15.0, salary_max_k=25.0),
        ]
        result, removed = filter_by_hard_limit(jobs)
        assert len(result) == 2
        assert removed == 0

    def test_hard_limit_remove_extreme(self):
        jobs = [
            StandardJob(title="A", company="C", city="北京", salary_min_k=1.0, salary_max_k=3.0),   # 低于 MIN
            StandardJob(title="B", company="C", city="上海", salary_min_k=100.0, salary_max_k=200.0), # 高于 MAX
            StandardJob(title="C", company="C", city="广州", salary_min_k=10.0, salary_max_k=20.0),   # 正常
        ]
        result, removed = filter_by_hard_limit(jobs)
        assert len(result) == 1
        assert removed == 2
        assert result[0].title == "C"

    def test_hard_limit_min_greater_than_max(self):
        """下限大于上限也应该被过滤"""
        jobs = [
            StandardJob(title="A", company="C", city="北京", salary_min_k=30.0, salary_max_k=15.0),
        ]
        result, removed = filter_by_hard_limit(jobs)
        assert len(result) == 0
        assert removed == 1

    def test_hard_limit_none_salary(self):
        """薪资为 None 的不参与硬限制过滤"""
        jobs = [
            StandardJob(title="A", company="C", city="北京", salary_min_k=None, salary_max_k=None),
        ]
        result, removed = filter_by_hard_limit(jobs)
        assert len(result) == 1
        assert removed == 0

    def test_hard_limit_dict_input(self):
        jobs = [
            {"title": "A", "salary_min_k": 1.0, "salary_max_k": 3.0},
            {"title": "B", "salary_min_k": 10.0, "salary_max_k": 20.0},
        ]
        result, removed = filter_by_hard_limit(jobs)
        assert len(result) == 1
        assert removed == 1

    def test_iqr_filter(self):
        jobs = []
        # 生成 48 个正常值（范围 ~10-34）
        for i in range(48):
            jobs.append(StandardJob(title=f"N{i}", company="C", city="北京", salary_min_k=10.0 + i * 0.5, salary_max_k=20.0))
        # 加 2 个极端值（远低于/高于 IQR 边界）
        jobs.append(StandardJob(title="OutlierLow", company="C", city="北京", salary_min_k=-50.0, salary_max_k=5.0))
        jobs.append(StandardJob(title="OutlierHigh", company="C", city="北京", salary_min_k=150.0, salary_max_k=300.0))

        result, removed = filter_by_iqr(jobs, field="salary_min_k", multiplier=1.5)
        assert removed == 2, f"应移除 2 个异常值, 实际移除 {removed}"
        assert len(result) == 48

    def test_iqr_empty(self):
        result, removed = filter_by_iqr([])
        assert result == []
        assert removed == 0


# ═══════════════════════════════════════
# 5. 技能提取
# ═══════════════════════════════════════

class TestSkillExtractor:
    """技能提取模块测试"""

    @pytest.fixture
    def extractor(self, skill_vocab_path):
        return SkillExtractor(skill_vocab_path)

    def test_extract_simple(self, extractor):
        text = "熟悉Python、Java、SQL等编程语言"
        skills = extractor.extract(text)
        assert "Python" in skills
        assert "Java" in skills
        assert "SQL" in skills  # SQL 在词库中

    def test_extract_with_synonyms(self, extractor):
        """同义词应映射为标准名"""
        text = "熟悉golang、js、es、k8s"
        skills = extractor.extract(text)
        assert "Go" in skills, f"golang 应映射为 Go, got {skills}"
        assert "JavaScript" in skills, f"js 应映射为 JavaScript, got {skills}"
        assert "Elasticsearch" in skills, f"es 应映射为 Elasticsearch, got {skills}"
        assert "Kubernetes" in skills, f"k8s 应映射为 Kubernetes, got {skills}"

    def test_extract_from_job_title(self, extractor):
        """职位标题+描述联合提取"""
        title = "Java开发工程师"
        desc = "熟悉Docker、Redis、SQL、Kubernetes等容器和数据库技术"
        skills = extractor.extract_from_job(title, desc)
        assert "Java" in skills
        assert "Redis" in skills
        assert "SQL" in skills
        assert "Docker" in skills
        assert "Kubernetes" in skills

    def test_extract_empty(self, extractor):
        assert extractor.extract("") == []
        assert extractor.extract(None) == []

    def test_extract_no_match(self, extractor):
        assert extractor.extract("这是一段没有技能词的文本") == []

    def test_extract_multiword_skills(self, extractor):
        """多词技能名应被完整匹配"""
        text = "熟悉Data Analysis和Microservices架构"
        skills = extractor.extract(text)
        assert "Data Analysis" in skills
        assert "Microservices" in skills

    def test_get_skill_count(self, extractor):
        count = extractor.get_skill_count()
        # 当前词库有 21 个技能词（阶段一），阶段二会通过 TF-IDL 扩展
        assert count >= 20, f"词库应包含 20+ 技能词, 实际 {count}"


# ═══════════════════════════════════════
# 6. 清洗管道集成
# ═══════════════════════════════════════

class TestCleaningPipeline:
    """清洗管道集成测试"""

    def test_pipeline_full(self, mock_jobs_50, skill_vocab_path, tmp_path):
        """完整管道执行"""
        pipeline = CleaningPipeline(vocab_path=skill_vocab_path)
        df = pipeline.run(mock_jobs_50, output_dir=str(tmp_path), apply_iqr=False)

        # 验证输出
        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0, "清洗后应有剩余数据"
        assert len(df) <= len(mock_jobs_50), "清洗后不应超过输入量"

        # 必含字段
        required_cols = [
            "title", "company", "city", "salary_raw", "salary_min_k", "salary_max_k",
            "experience_years", "education_level", "industry", "skills"
        ]
        for col in required_cols:
            assert col in df.columns, f"缺少字段: {col}"

        # 薪资解析成功
        assert df["salary_min_k"].notna().sum() > 0, "应有薪资解析成功的记录"
        assert (df["salary_min_k"] >= 2).all(), "薪资下限不应低于 2K"
        assert (df["salary_max_k"] <= 80).all(), "薪资上限不应高于 80K"

        # 经验/学历映射成功
        assert df["experience_years"].notna().sum() > 0
        assert df["education_level"].notna().sum() > 0

        # 行业标准化
        assert df["industry"].notna().sum() > 0

        # 技能提取成功
        non_empty_skills = df["skills"].str.len().sum()
        assert non_empty_skills > 0, "应有技能标签被提取"

        # 缺失率
        missing_rate = pipeline._missing_rate(df)
        assert missing_rate < 1.0, f"缺失率({missing_rate}%) 应 < 1%"

    def test_pipeline_output_files(self, mock_jobs_50, skill_vocab_path, tmp_path):
        """验证输出文件存在"""
        pipeline = CleaningPipeline(vocab_path=skill_vocab_path)
        pipeline.run(mock_jobs_50, output_dir=str(tmp_path))

        # Parquet 文件
        assert os.path.exists(os.path.join(tmp_path, "cleaned_data.parquet"))
        # 分区存储
        assert os.path.exists(os.path.join(tmp_path, "partitioned"))

    def test_pipeline_empty_input(self, skill_vocab_path, tmp_path):
        """空输入测试"""
        pipeline = CleaningPipeline(vocab_path=skill_vocab_path)
        df = pipeline.run([], output_dir=str(tmp_path))
        assert len(df) == 0
        # Parquet 文件应存在（空 DataFrame 也能导出）
        assert os.path.exists(os.path.join(tmp_path, "cleaned_data.parquet"))
        # 空数据不会创建分区目录
        assert not os.path.exists(os.path.join(tmp_path, "partitioned"))

    def test_pipeline_salary_unparseable(self, skill_vocab_path, tmp_path):
        """所有薪资无法解析时，输出为空"""
        jobs = [StandardJob(title="A", company="C", city="北京", salary_raw="面议")]
        pipeline = CleaningPipeline(vocab_path=skill_vocab_path)
        df = pipeline.run(jobs, output_dir=str(tmp_path))
        assert len(df) == 0


class TestPipelineFromAdapted:
    """run_pipeline_from_adapted 测试"""

    def test_adapted_directory_not_found(self):
        """不存在的目录应抛出 FileNotFoundError"""
        from src.cleaning.pipeline import run_pipeline_from_adapted
        with pytest.raises(FileNotFoundError):
            run_pipeline_from_adapted(adapted_dir="/tmp/nonexistent_adapted")

    def test_adapted_empty_directory(self, tmp_path):
        """空目录（无 JSON 文件）应抛出 FileNotFoundError"""
        from src.cleaning.pipeline import run_pipeline_from_adapted
        empty_dir = os.path.join(tmp_path, "adapted")
        os.makedirs(empty_dir)
        with pytest.raises(FileNotFoundError):
            run_pipeline_from_adapted(adapted_dir=empty_dir)

    def test_adapted_run(self, tmp_path, skill_vocab_path):
        """使用临时 adapted JSON 运行管道"""
        import json
        from src.cleaning.pipeline import run_pipeline_from_adapted
        from src.adapter.mock_generator import generate_mock_jobs

        # 生成 10 条 mock 数据并保存为 adapted JSON
        jobs = generate_mock_jobs(count=10, seed=42)
        adapted_dir = os.path.join(tmp_path, "adapted")
        os.makedirs(adapted_dir)
        records = [j.to_dict() for j in jobs]
        with open(os.path.join(adapted_dir, "test_adapted.json"), "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False)

        output_dir = os.path.join(tmp_path, "cleaned")
        df = run_pipeline_from_adapted(
            adapted_dir=adapted_dir,
            output_dir=output_dir,
            vocab_path=skill_vocab_path,
            apply_iqr=False,
        )

        assert isinstance(df, type(pd.DataFrame()))
        assert len(df) > 0
        assert os.path.exists(os.path.join(output_dir, "cleaned_data.parquet"))

        # 必含字段
        for col in ["title", "company", "city", "salary_min_k", "salary_max_k"]:
            assert col in df.columns, f"缺少字段: {col}"

    def test_adapted_with_iqr(self, tmp_path, skill_vocab_path):
        """应用 IQR 过滤的 adapted 管道"""
        import json
        from src.cleaning.pipeline import run_pipeline_from_adapted
        from src.adapter.mock_generator import generate_mock_jobs

        jobs = generate_mock_jobs(count=20, seed=99)
        adapted_dir = os.path.join(tmp_path, "adapted_iqr")
        os.makedirs(adapted_dir)
        records = [j.to_dict() for j in jobs]
        with open(os.path.join(adapted_dir, "data.json"), "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False)

        output_dir = os.path.join(tmp_path, "cleaned_iqr")
        df = run_pipeline_from_adapted(
            adapted_dir=adapted_dir,
            output_dir=output_dir,
            vocab_path=skill_vocab_path,
            apply_iqr=True,
        )
        assert len(df) <= len(jobs)
        assert os.path.exists(os.path.join(output_dir, "cleaned_data.parquet"))
