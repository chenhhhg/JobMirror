"""爬虫层单元测试：导入与基本功能"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from src.adapter.wuyou_adapter import WuyouAdapter
from src.adapter.zhipin_adapter import ZhipinAdapter
from src.crawler.base import BaseCrawler, WafBlocked
from src.crawler.wuyou import WuyouFetcher
from src.crawler.zhipin import ZhipinFetcher
from src.crawler.utils import random_user_agent, RateLimiter, TokenBucket


# ── Mock 对象 ──

class MockPage:
    """Mock Playwright Page"""
    pass


class MockBrowserSession:
    """Mock BrowserSession"""
    def __init__(self):
        self.page = MockPage()


# ═══════════════════════════════════════
# 导入测试
# ═══════════════════════════════════════

class TestCrawlerImports:
    """爬虫模块导入测试"""

    def test_wuyou_adapter_import(self):
        assert WuyouAdapter is not None

    def test_zhipin_adapter_import(self):
        assert ZhipinAdapter is not None

    def test_base_crawler_import(self):
        assert BaseCrawler is not None
        assert WafBlocked is not None

    def test_wuyou_fetcher_import(self):
        assert WuyouFetcher is not None

    def test_zhipin_fetcher_import(self):
        assert ZhipinFetcher is not None

    def test_utils_import(self):
        assert random_user_agent is not None
        assert RateLimiter is not None
        assert TokenBucket is not None


# ═══════════════════════════════════════
# 爬虫结构测试
# ═══════════════════════════════════════

class TestCrawlerStructure:
    """爬虫结构验证"""

    def test_base_crawler_abstract(self):
        """BaseCrawler 不能直接实例化"""
        with pytest.raises(TypeError):
            BaseCrawler()

    def test_wuyou_fetcher_has_crawl(self):
        """WuyouFetcher 应有 crawl 方法"""
        assert hasattr(WuyouFetcher, "crawl")

    def test_zhipin_fetcher_has_crawl(self):
        """ZhipinFetcher 应有 crawl 方法"""
        assert hasattr(ZhipinFetcher, "crawl")

    def test_wuyou_fetcher_inherits_base_methods(self):
        """WuyouFetcher 继承 BaseCrawler 方法"""
        assert hasattr(WuyouFetcher, "log")
        assert hasattr(WuyouFetcher, "save_screenshot")

    def test_zhipin_fetcher_inherits_base_methods(self):
        """ZhipinFetcher 继承 BaseCrawler 方法"""
        assert hasattr(ZhipinFetcher, "log")
        assert hasattr(ZhipinFetcher, "save_screenshot")

    def test_crawl_is_abstract(self):
        """BaseCrawler.crawl 是抽象方法"""
        assert BaseCrawler.crawl.__isabstractmethod__


# ═══════════════════════════════════════
# 爬虫工具函数测试
# ═══════════════════════════════════════

class TestCrawlerUtils:
    """爬虫工具函数测试"""

    def test_random_user_agent(self):
        """随机 UA 应以 Mozilla 开头"""
        ua = random_user_agent()
        assert ua.startswith("Mozilla")
        assert len(ua) > 20

    def test_user_agent_randomness(self):
        """多次调用应返回不同 UA"""
        uas = {random_user_agent() for _ in range(5)}
        assert len(uas) > 1, "UA 应有随机性"

    def test_rate_limiter_creation(self):
        """RateLimiter 可创建"""
        rl = RateLimiter(min_interval=1.0)
        assert rl is not None
        assert rl.min_interval == 1.0

    def test_rate_limiter_wait(self):
        """连续调用 wait 应阻塞（最小间隔内）"""
        import time
        rl = RateLimiter(min_interval=0.01)
        rl.wait()
        t0 = time.time()
        rl.wait()
        elapsed = time.time() - t0
        assert elapsed >= 0.009, f"等待时间不足: {elapsed}"

    def test_token_bucket_creation(self):
        """TokenBucket 可创建"""
        tb = TokenBucket(rate_per_sec=5, burst=10)
        assert tb is not None
        assert tb._rate == 5
        assert tb._burst == 10


# ═══════════════════════════════════════
# WuyouFetcher 测试
# ═══════════════════════════════════════

class TestWuyouFetcher:
    """WuyouFetcher 基本测试"""

    @pytest.fixture
    def session(self):
        return MockBrowserSession()

    @pytest.fixture
    def limiter(self):
        return TokenBucket(rate_per_sec=10, burst=10)

    def test_create_fetcher(self, session, limiter):
        """创建 fetcher 实例"""
        f = WuyouFetcher(session=session, limiter=limiter)
        assert f is not None
        assert f.session is session
        assert f.limiter is limiter


# ═══════════════════════════════════════
# ZhipinFetcher 测试
# ═══════════════════════════════════════

class TestZhipinFetcher:
    """ZhipinFetcher 基本测试"""

    @pytest.fixture
    def session(self):
        return MockBrowserSession()

    @pytest.fixture
    def limiter(self):
        return TokenBucket(rate_per_sec=10, burst=10)

    def test_create_fetcher(self, session, limiter):
        """创建 fetcher 实例"""
        f = ZhipinFetcher(session=session, limiter=limiter)
        assert f is not None
        assert f.session is session
        assert f.limiter is limiter
