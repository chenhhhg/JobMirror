"""内存缓存：5分钟 TTL 的 LRU 缓存，装饰器方式用于 API 层"""

import time
import functools
from typing import Any, Callable


class LRUCache:
    """简单 LRU 缓存，支持 TTL"""

    def __init__(self, capacity: int = 128, ttl: int = 300):
        """
        Args:
            capacity: 最大缓存条目数
            ttl: 过期时间（秒），默认 300s = 5min
        """
        self.capacity = capacity
        self.ttl = ttl
        self._cache: dict = {}
        self._access_order: list = []

    def get(self, key: str) -> Any:
        if key not in self._cache:
            return None
        value, expiry = self._cache[key]
        if time.time() > expiry:
            del self._cache[key]
            self._access_order.remove(key)
            return None
        # 更新访问顺序
        self._access_order.remove(key)
        self._access_order.append(key)
        return value

    def set(self, key: str, value: Any):
        if key in self._cache:
            self._access_order.remove(key)
        elif len(self._cache) >= self.capacity:
            # 淘汰最久未访问
            oldest = self._access_order.pop(0)
            del self._cache[oldest]

        self._cache[key] = (value, time.time() + self.ttl)
        self._access_order.append(key)

    def invalidate(self, key: str):
        if key in self._cache:
            del self._cache[key]
            self._access_order.remove(key)

    def clear(self):
        self._cache.clear()
        self._access_order.clear()

    @property
    def size(self) -> int:
        return len(self._cache)


# 全局缓存实例
_api_cache = LRUCache(capacity=256, ttl=300)


def cached(func: Callable) -> Callable:
    """缓存装饰器：基于函数名和参数生成 key"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        key = f"{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
        result = _api_cache.get(key)
        if result is not None:
            return result
        result = func(*args, **kwargs)
        _api_cache.set(key, result)
        return result
    return wrapper


def invalidate_cache(pattern: str = ""):
    """按模式失效缓存（留空则全部失效）"""
    if not pattern:
        _api_cache.clear()
        return
    keys_to_remove = [k for k in _api_cache._access_order if pattern in k]
    for k in keys_to_remove:
        _api_cache.invalidate(k)
