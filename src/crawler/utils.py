"""爬虫工具模块：全面随机化 + 代理池 + 速率控制 + 重试

所有可被反爬利用的静态特征，在此集中随机化。
"""

import os
import random
import time
import json
import functools
import threading
import logging
from typing import Callable, Any, Optional

# ═══════════════════════════════════════
# 代理池
# ═══════════════════════════════════════

# 推荐的付费代理服务（需自行填入）
# 格式: ["http://user:pass@host:port", "socks5://user:pass@host:port"]
PAID_PROXY_LIST: list[str] = []

# 免费代理列表（来源于公开免费代理网站，时效性有限）
# 这些代理可能随时失效，仅作低保底
FREE_PROXY_LIST: list[str] = [
    # 以下仅为示例，实际使用时建议通过 API 获取实时代理
]

# 代理配置文件路径（可选）：data/proxies.json
PROXY_CONFIG_PATH = os.path.join("data", "proxies.json")


def load_proxies() -> list[str]:
    """从配置文件和预设源加载代理列表

    优先级: 付费预设 > JSON 配置文件 > 免费预设
    """
    proxies = list(PAID_PROXY_LIST)

    # 尝试加载 data/proxies.json
    if os.path.isfile(PROXY_CONFIG_PATH):
        try:
            with open(PROXY_CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            extra = cfg if isinstance(cfg, list) else cfg.get("proxies", [])
            if isinstance(extra, list):
                proxies.extend(p for p in extra if p not in proxies)
        except Exception:
            pass

    proxies.extend(p for p in FREE_PROXY_LIST if p not in proxies)
    return proxies


def random_proxy() -> Optional[str]:
    """从代理池中随机返回一个代理，没有则返回 None"""
    proxies = load_proxies()
    if not proxies:
        return None
    return random.choice(proxies)


def proxy_count() -> int:
    """返回当前可用代理数量"""
    return len(load_proxies())


# ═══════════════════════════════════════
# User-Agent 池（30+ 变体）
# ═══════════════════════════════════════

_USER_AGENTS = [
    # ── Chrome macOS (125~120) ──
    f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36"
    for v in range(120, 128)
] + [
    # ── Chrome Windows ──
    f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36"
    for v in range(120, 128)
] + [
    # ── Edge Windows ──
    f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36 Edg/{v}.0.0.0"
    for v in range(120, 126)
] + [
    # ── Firefox macOS/Windows ──
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    # ── Safari macOS ──
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    # ── Chrome Linux ──
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]

# 备选应景 UA（偏技术招聘站点偏好）
_ALTERNATE_MOBILE_UA = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
]


def random_user_agent(mobile: bool = False) -> str:
    """随机返回一个 User-Agent"""
    pool = _USER_AGENTS + (_ALTERNATE_MOBILE_UA if mobile else [])
    return random.choice(pool)


# ═══════════════════════════════════════
# Viewport 随机化
# ═══════════════════════════════════════

# 常见的屏幕分辨率组合
VIEWPORTS = [
    # MacBook Pro / Air
    {"width": 1440, "height": 900},
    {"width": 1440, "height": 900},  # 权重高一点
    {"width": 1680, "height": 1050},
    {"width": 1920, "height": 1080},
    # 外接显示器
    {"width": 2560, "height": 1440},
    {"width": 1920, "height": 1200},
    # 小屏笔记本
    {"width": 1366, "height": 768},
    {"width": 1280, "height": 800},
]


def random_viewport() -> dict:
    """随机返回 viewport 尺寸"""
    vp = random.choice(VIEWPORTS).copy()
    # 加微小抖动（±10px），避免精确匹配指纹
    vp["width"] += random.randint(-5, 5)
    vp["height"] += random.randint(-5, 5)
    return vp


# ═══════════════════════════════════════
# Locale / Timezone 随机化
# ═══════════════════════════════════════

LOCALES = [
    "zh-CN", "zh-CN", "zh-CN",  # 权重 3
    "zh-TW",                    # 权重 1
    "en-US",                    # 用作干扰
]

TIMEZONES = [
    "Asia/Shanghai",
    "Asia/Shanghai",
    "Asia/Shanghai",
    "Asia/Chongqing",
    "Asia/Harbin",
]

COLOR_SCHEMES = ["light", "light", "dark"]  # light 权重更高


def random_locale() -> str:
    return random.choice(LOCALES)


def random_timezone() -> str:
    return random.choice(TIMEZONES)


def random_color_scheme() -> str:
    return random.choice(COLOR_SCHEMES)


def build_fingerprint_args(randomize: bool = True) -> dict:
    """返回 launch_persistent_context 的指纹参数（不含 proxy）

    供 BrowserSession 使用，复用本模块已有的随机化函数。
    """
    if not randomize:
        return {
            "user_agent": _USER_AGENTS[0],
            "viewport": {"width": 1920, "height": 1080},
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
        }
    return {
        "user_agent": random_user_agent(),
        "viewport": random_viewport(),
        "locale": random_locale(),
        "timezone_id": random_timezone(),
        "color_scheme": random_color_scheme(),
        "extra_http_headers": {
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    }


# ═══════════════════════════════════════
# Playwright 上下文工厂
# ═══════════════════════════════════════

def create_randomized_context(playwright,
                              mobile: bool = False,
                              proxy_url: Optional[str] = None,
                              extra_headers: Optional[dict] = None):
    """创建全面随机化的 Playwright browser context

    参数:
        playwright: playwright.sync_api 实例
        mobile: 是否使用移动端 UA
        proxy_url: 代理 URL（如 "http://user:pass@host:port"）
        extra_headers: 额外请求头

    返回:
        (browser, context) 元组
    """
    ua = random_user_agent(mobile=mobile)
    vp = random_viewport()
    locale_val = random_locale()
    tz = random_timezone()

    logger = logging.getLogger("crawler")
    logger.debug(f"  🎲 UA={ua[:60]}... | VP={vp['width']}x{vp['height']} | "
                 f"Locale={locale_val} | TZ={tz}")

    context_args = {
        "user_agent": ua,
        "viewport": vp,
        "locale": locale_val,
        "timezone_id": tz,
        "color_scheme": random_color_scheme(),
        "device_scale_factor": random.choice([1, 2]),
        "has_touch": False,
        "is_mobile": mobile,
    }

    # 随机决定是否装额外请求头
    headers = {
        "Accept-Language": f"{locale_val},{locale_val[:2]};q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": random.choice(["no-cache", "max-age=0"]),
    }
    if extra_headers:
        headers.update(extra_headers)
    context_args["extra_http_headers"] = headers

    # 代理
    if proxy_url:
        context_args["proxy"] = {"server": proxy_url}

    # 随机化 geolocation（基于中国城市大致坐标）
    if random.random() < 0.3:  # 30% 概率设置地理位置
        context_args["geolocation"] = random.choice([
            {"latitude": 39.90, "longitude": 116.40},  # 北京
            {"latitude": 31.23, "longitude": 121.47},  # 上海
            {"latitude": 23.13, "longitude": 113.27},  # 广州
            {"latitude": 22.54, "longitude": 114.06},  # 深圳
            {"latitude": 30.27, "longitude": 120.15},  # 杭州
        ])
        context_args["permissions"] = ["geolocation"]

    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(**context_args)
    return browser, context


# ═══════════════════════════════════════
# 速率控制
# ═══════════════════════════════════════

class RateLimiter:
    """速率限制器（带随机抖动）"""

    def __init__(self, min_interval: float = 5.0, jitter: float = 0.3):
        """
        Args:
            min_interval: 最小间隔秒数
            jitter: 抖动因子（增加 0~jitter 的随机延迟）
        """
        self.min_interval = min_interval
        self.jitter = jitter
        self._last_request_time: float = 0

    def wait(self):
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self.min_interval:
            sleep_time = (self.min_interval - elapsed) * random.uniform(1, 1 + self.jitter)
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def reset(self):
        self._last_request_time = 0


class TokenBucket:
    """进程级线程安全令牌桶限速器（所有 worker 共享一个实例）

    用法:
        limiter = TokenBucket(rate_per_sec=0.5, burst=1)  # 每 2 秒 1 个
        limiter.acquire()
    """

    def __init__(self, rate_per_sec: float = 0.5, burst: int = 1):
        """
        Args:
            rate_per_sec: 每秒补充的令牌数（即 QPS）
            burst: 最大突发令牌数
        """
        self._rate = rate_per_sec
        self._burst = burst
        self._tokens = float(burst)
        self._ts = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """获取一个令牌（阻塞直到可用）"""
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._ts
            self._tokens = min(self._burst, self._tokens + elapsed * self._rate)
            self._ts = now
            if self._tokens < 1:
                wait = (1 - self._tokens) / self._rate
                time.sleep(wait)
                self._tokens = 0.0
            else:
                self._tokens -= 1


# ═══════════════════════════════════════
# 重试装饰器（带日志）
# ═══════════════════════════════════════

def retry_on_failure(max_retries: int = 3, exceptions: tuple = (Exception,),
                     delay: float = 2.0, backoff: float = 2.0) -> Callable:
    """重试装饰器"""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exc = None
            current_delay = delay
            logger = logging.getLogger("crawler")
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exc = e
                    if attempt < max_retries:
                        jitter = random.uniform(0, 0.5 * current_delay)
                        sleep_time = current_delay + jitter
                        logger.warning(f"  ⚠ 重试 {attempt+1}/{max_retries}: {e}，等待 {sleep_time:.1f}s")
                        time.sleep(sleep_time)
                        current_delay *= backoff
            raise last_exc  # type: ignore
        return wrapper
    return decorator
