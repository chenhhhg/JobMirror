"""爬虫抽象基类 + WafBlocked 异常

三层架构中的 Layer 2/3 接口定义：
- BaseCrawler: 所有爬虫的基类
- WafBlocked: WAF 拦截专用异常
"""

import os
import logging
from datetime import datetime
from abc import ABC, abstractmethod
from typing import List, Optional

# 截图输出目录
SCREENSHOT_DIR = os.path.join("data", "logs", "screenshots")


class WafBlocked(Exception):
    """WAF 拦截异常 — 当爬取被 WAF 拦截时抛出

    由 Layer 3（SiteFetcher）检测到 WAF 时抛出，
    由 Layer 2（CrawlScheduler）捕获并跳过该城市/关键词。
    """
    pass


class BaseCrawler(ABC):
    """爬虫抽象基类

    所有爬虫（WuyouFetcher, ZhipinFetcher）继承此基类。
    """

    def __init__(self, logger: Optional[logging.Logger] = None,
                 randomize: bool = True):
        self.logger = logger
        self.randomize = randomize

    def log(self, msg: str, level: str = "info"):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
        else:
            print(msg)

    def save_screenshot(self, page, tag: str, keyword: str = "",
                        city: str = "", page_num: int = 0) -> Optional[str]:
        """截图保存到 data/logs/screenshots/"""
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
    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        """爬取指定城市/关键词的多页数据"""
        ...
