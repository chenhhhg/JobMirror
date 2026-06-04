"""Layer 1 · 浏览器管理层 — 线程独立的 Playwright 浏览器会话

每个 worker 线程拥有自己独立的 BrowserSession。
所有方法必须在创建它的同一线程中调用。
"""

import os
import time
import random
import logging
import threading
from typing import Optional

from .utils import build_fingerprint_args

# 持久化浏览器 profile 目录
PROFILE_BASE = os.path.join("data", "browser_profiles")
os.makedirs(PROFILE_BASE, exist_ok=True)


class BrowserSession:
    """线程内独立的 Playwright 浏览器会话。

    职责：
    - 启动线程独立浏览器（持久化 context，cookie 落盘）
    - 应用随机化指纹
    - 提供 page / 健康检查 / 有界重建 / 彻底关闭
    - 不跨线程、不用全局单例
    """

    def __init__(self, randomize: bool = True,
                 user_data_dir: Optional[str] = None,
                 logger: Optional[logging.Logger] = None):
        self._pw = None
        self._context = None
        self._page = None
        self.randomize = randomize
        self.user_data_dir = user_data_dir or os.path.join(
            PROFILE_BASE, threading.current_thread().name or "default"
        )
        self.log = logger or logging.getLogger("crawler")
        self._started = False

    def start(self) -> None:
        """启动浏览器（持久化 context）"""
        if self._started:
            return

        # 确保 profile 目录不存在 SingletonLock 冲突
        os.makedirs(self.user_data_dir, exist_ok=True)

        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        fingerprint = build_fingerprint_args(self.randomize)

        # 使用持久化 context：cookie 落盘复用，更接近真实用户
        self._context = self._pw.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            channel="chrome",
            headless=False,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled"
                # "--headless=new",
            ],
            **fingerprint,
        )

        # 应用 Stealth 补丁
        # 默认会把 navigator.languages 强制成 ('en-US','en')，国内站点易暴露，
        # 覆盖为 zh-CN。
        try:
            from playwright_stealth import Stealth
            Stealth(
                navigator_languages_override=("zh-CN", "zh"),
            ).apply_stealth_sync(self._context)
            self.log.debug("  🕵️ Stealth 补丁已应用")
        except ImportError:
            self.log.debug("  ⚠ playwright-stealth 未安装，跳过指纹补丁")

        self._page = self._context.new_page()
        self._started = True
        self.log.info(f"  ✅ 浏览器就绪 (profile: {os.path.basename(self.user_data_dir)})")

    @property
    def page(self):
        """获取当前 page（必须先 start()）"""
        return self._page

    def is_healthy(self) -> bool:
        """检查浏览器状态是否健康"""
        try:
            return (self._context is not None
                    and self._page is not None
                    and not self._page.is_closed())
        except Exception:
            return False

    def recreate(self) -> None:
        """同线程内重建浏览器"""
        self.log.warning("  🔄 浏览器重建...")
        self.close()
        self.start()

    def close(self) -> None:
        """同线程内彻底关闭浏览器"""
        self._started = False
        for obj in (self._page, self._context):
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._pw = self._context = self._page = None
        self.log.debug("  🗑️ 浏览器已关闭")
