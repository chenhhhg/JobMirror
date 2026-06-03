"""爬虫抽象基类：定义统一接口"""

import logging
from abc import ABC, abstractmethod
from typing import List, Any, Optional


class BaseCrawler(ABC):
    """爬虫抽象基类"""

    def __init__(self, delay: float = 5.0, max_retries: int = 3,
                 logger: logging.Logger = None):
        """
        Args:
            delay: 每次请求间隔（秒），不低于 5s
            max_retries: 失败重试次数
            logger: 日志记录器，不传则用 print
        """
        self.delay = max(delay, 5.0)
        self.max_retries = max_retries
        self.logger = logger

    def log(self, msg: str, level: str = "info"):
        """统一输出：有 logger 走 logger，否则 fallback print"""
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
        else:
            print(msg)

    @abstractmethod
    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        """抓取一页职位列表，返回原始数据 dict 列表"""
        ...

    @abstractmethod
    def fetch_detail(self, url: str) -> Optional[dict]:
        """抓取单个职位详情页，返回原始数据 dict"""
        ...

    @abstractmethod
    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        """爬取指定关键词/城市的多页数据"""
        ...
