"""爬虫工具模块：User-Agent 池、请求间隔控制、重试装饰器"""

import random
import time
import functools
from typing import Callable, Any

# ── User-Agent 池 ───────────────────
USER_AGENTS = [
    # Chrome macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    # Chrome Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Edge Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
    # Firefox macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0",
    # Safari macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    # Chrome Linux
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]


def random_user_agent() -> str:
    """随机返回一个 User-Agent"""
    return random.choice(USER_AGENTS)


# ── 请求间隔控制 ───────────────────
class RateLimiter:
    """速率限制器"""

    def __init__(self, min_interval: float = 5.0):
        self.min_interval = min_interval
        self._last_request_time: float = 0

    def wait(self):
        """等待至下次允许请求的时间"""
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self.min_interval:
            sleep_time = self.min_interval - elapsed + random.uniform(0, 1)
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def reset(self):
        self._last_request_time = 0


# ── 重试装饰器 ───────────────────
def retry_on_failure(max_retries: int = 3, exceptions: tuple = (Exception,),
                     delay: float = 2.0, backoff: float = 2.0) -> Callable:
    """重试装饰器

    Args:
        max_retries: 最大重试次数
        exceptions: 需要重试的异常类型
        delay: 首次重试等待秒数
        backoff: 每次重试等待倍数
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exc = None
            current_delay = delay
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exc = e
                    if attempt < max_retries:
                        jitter = random.uniform(0, 0.5 * current_delay)
                        sleep_time = current_delay + jitter
                        print(f"  ⚠ 重试 {attempt + 1}/{max_retries}: {e}，等待 {sleep_time:.1f}s")
                        time.sleep(sleep_time)
                        current_delay *= backoff
            raise last_exc  # type: ignore
        return wrapper
    return decorator
