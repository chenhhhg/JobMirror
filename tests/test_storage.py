"""存储层测试：DuckDB 引擎 + 缓存"""

import sys
import os
import time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd

from src.storage.cache import LRUCache, cached, _api_cache, invalidate_cache


# ═══════════════════════════════════════
# 缓存测试
# ═══════════════════════════════════════

class TestLRUCache:
    """LRU 缓存单元测试"""

    def test_get_set(self):
        cache = LRUCache(capacity=10, ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing(self):
        cache = LRUCache()
        assert cache.get("nonexistent") is None

    def test_ttl_expiry(self):
        cache = LRUCache(ttl=0.1)  # 100ms TTL
        cache.set("key", "value")
        assert cache.get("key") == "value"
        time.sleep(0.15)
        assert cache.get("key") is None

    def test_lru_eviction(self):
        cache = LRUCache(capacity=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)  # 应淘汰 "a"
        assert cache.get("a") is None
        assert cache.get("b") == 2
        assert cache.get("d") == 4

    def test_lru_access_order(self):
        """访问过的 key 应该被提升"""
        cache = LRUCache(capacity=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.get("a")  # 访问 a，提升
        cache.set("d", 4)  # 应淘汰 "b"（最久未访问）
        assert cache.get("a") == 1
        assert cache.get("b") is None
        assert cache.get("d") == 4

    def test_invalidate(self):
        cache = LRUCache()
        cache.set("key1", "v1")
        cache.set("key2", "v2")
        cache.invalidate("key1")
        assert cache.get("key1") is None
        assert cache.get("key2") == "v2"

    def test_clear(self):
        cache = LRUCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert cache.size == 0

    def test_size(self):
        cache = LRUCache(capacity=10)
        assert cache.size == 0
        cache.set("a", 1)
        assert cache.size == 1
        cache.set("b", 2)
        assert cache.size == 2


class TestCachedDecorator:
    """缓存装饰器测试"""

    def teardown_method(self):
        _api_cache.clear()

    def test_cached_decorator(self):
        call_count = 0

        @cached
        def add(a, b):
            nonlocal call_count
            call_count += 1
            return a + b

        # 首次调用
        assert add(1, 2) == 3
        assert call_count == 1

        # 相同参数应命中缓存
        assert add(1, 2) == 3
        assert call_count == 1

        # 不同参数应重新计算
        assert add(3, 4) == 7
        assert call_count == 2

    def test_invalidate_cache(self):
        call_count = 0

        @cached
        def func(x):
            nonlocal call_count
            call_count += 1
            return x * 2

        func(5)
        assert call_count == 1
        invalidate_cache()
        func(5)
        assert call_count == 2  # 缓存清空后重新计算


# ═══════════════════════════════════════
# DuckDB 引擎测试
# ═══════════════════════════════════════

class TestQueryEngine:
    """DuckDB 引擎测试"""

    @pytest.fixture(autouse=True)
    def setup(self, tmp_path):
        # 创建测试 Parquet 文件
        df = pd.DataFrame({
            "city": ["北京", "北京", "上海", "上海", "广州"],
            "salary_min_k": [15.0, 25.0, 20.0, 10.0, 18.0],
            "salary_max_k": [25.0, 40.0, 35.0, 20.0, 30.0],
            "industry": ["互联网/IT", "互联网/IT", "金融", "金融", "互联网/IT"],
            "experience_years": [1.0, 3.0, 5.0, 2.0, 4.0],
            "education_level": [3, 4, 3, 2, 3],
            "skills": ["Python;Java", "Go;K8s", "SQL;Python", "Excel;SQL", "Java;Spring"],
            "company": ["A", "B", "C", "D", "E"],
            "title": ["工程师", "架构师", "分析师", "专员", "工程师"],
            "company_size": ["100-499人", "500-999人", "10000人以上", "20-99人", "100-499人"],
        })
        self.parquet_path = os.path.join(tmp_path, "test_data.parquet")
        df.to_parquet(self.parquet_path, index=False)

        from src.storage.engine import QueryEngine
        self.engine = QueryEngine(parquet_path=self.parquet_path)

    def test_query(self):
        sql = f"SELECT COUNT(*) AS cnt FROM read_parquet('{self.parquet_path}')"
        df = self.engine.query(sql)
        assert df.iloc[0]["cnt"] == 5

    def test_city_salary_summary(self):
        df = self.engine.city_salary_summary()
        assert len(df) == 3
        assert "city" in df.columns
        assert "median_salary" in df.columns
        # 按中位数降序
        assert df.iloc[0]["city"] == "北京"  # 北京中位数 (15+25)/2=20

    def test_industry_salary_summary(self):
        df = self.engine.industry_salary_summary()
        assert len(df) == 2  # 两个行业

    def test_experience_salary_summary(self):
        df = self.engine.experience_salary_summary()
        assert len(df) == 5  # 5 个经验年数

    def test_filter_view(self):
        # 单条件
        df = self.engine.filter_view(city="北京")
        assert len(df) == 2
        assert all(df["city"] == "北京")

        # 多条件
        df = self.engine.filter_view(city="北京", exp_min=2, exp_max=4)
        assert len(df) == 1  # 北京中 experience_years∈[2,4] 只有 3.0

        # 无匹配
        df = self.engine.filter_view(city="不存在")
        assert len(df) == 0

    def test_get_kpi(self):
        kpi = self.engine.get_kpi()
        assert kpi["total_jobs"] == 5
        assert kpi["city_count"] == 3
        assert kpi["company_count"] == 5
        assert kpi["avg_salary"] > 0

    def test_get_skills_data(self):
        df = self.engine.get_skills_data()
        assert len(df) > 0
        assert "skill" in df.columns
        assert "count" in df.columns

    def test_close(self):
        self.engine.close()
        assert self.engine._conn is None
