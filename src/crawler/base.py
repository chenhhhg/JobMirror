"""爬虫抽象基类：定义统一接口"""

import os
import logging
from datetime import datetime
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from .utils import create_randomized_context, random_proxy, random_user_agent

# 截图输出目录
SCREENSHOT_DIR = os.path.join("data", "logs", "screenshots")


class BaseCrawler(ABC):
    """爬虫抽象基类"""

    def __init__(self, delay: float = 5.0, max_retries: int = 3,
                 logger: logging.Logger = None,
                 proxy: Optional[str] = None,
                 randomize: bool = True):
        """
        Args:
            delay: 每次请求间隔（秒），不低于 5s
            max_retries: 失败重试次数
            logger: 日志记录器，不传则用 print
            proxy: 代理 URL（如 "http://user:pass@host:port"），
                   不传则自动从代理池选取
            randomize: 是否随机化 UA/Viewport/Locale 等指纹参数
        """
        self.delay = max(delay, 5.0)
        self.max_retries = max_retries
        self.logger = logger
        self.proxy = proxy
        self.randomize = randomize

    def log(self, msg: str, level: str = "info"):
        """统一输出：有 logger 走 logger，否则 fallback print"""
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
        else:
            print(msg)

    def get_proxy(self) -> Optional[str]:
        """返回最终使用的代理（指定值 > 代理池随机）"""
        if self.proxy:
            return self.proxy
        if self.randomize:
            return random_proxy()
        return None

    def new_browser_context(self, playwright, mobile: bool = False,
                            extra_headers: Optional[dict] = None
                            ) -> Tuple:
        """创建 Playwright 浏览器 + 随机化上下文

        如果 self.randomize=True，使用 utils 提供的全面随机化；
        否则使用精简配置（仅设 UA）。
        """
        proxy_url = self.get_proxy()
        if proxy_url:
            src = "（指定）" if self.proxy else "（池选）"
            self.log(f"  🛡️ 代理: {proxy_url[:50]}... {src}", level="debug")

        if self.randomize:
            return create_randomized_context(
                playwright,
                mobile=mobile,
                proxy_url=proxy_url,
                extra_headers=extra_headers,
            )
        else:
            # 降级：仅随机 UA，不做指纹随机化
            ua = random_user_agent(mobile=mobile)
            context_args = {"user_agent": ua, "viewport": {"width": 1920, "height": 1080}}
            if proxy_url:
                context_args["proxy"] = {"server": proxy_url}
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(**context_args)
            return browser, context

    def save_screenshot(self, page, tag: str, keyword: str = "",
                        city: str = "", page_num: int = 0) -> Optional[str]:
        """对当前页面截图，保存到 data/logs/screenshots/，返回绝对路径"""
        ts = datetime.now().strftime("%H%M%S")
        safe_kw = keyword.replace("/", "_").replace(" ", "_") if keyword else "unknown"
        safe_city = city.replace("/", "_") if city else "unknown"
        fname = f"{safe_city}_{safe_kw}_p{page_num}_{tag}_{ts}.png"
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        filepath = os.path.join(SCREENSHOT_DIR, fname)

        try:
            page.screenshot(path=filepath, full_page=False)
            abspath = os.path.abspath(filepath)
            self.log(f"  📸 截图已保存: {abspath}")
            return abspath
        except Exception as e:
            self.log(f"  ⚠ 截图失败: {e}", level="warning")
            return None

    @abstractmethod
    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        ...

    @abstractmethod
    def fetch_detail(self, url: str) -> Optional[dict]:
        ...

    @abstractmethod
    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        ...
