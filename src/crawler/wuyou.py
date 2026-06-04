"""前程无忧爬虫（Layer 3）：Response 监听 + 点击翻页

流程：
1. goto 搜索页 HTML（前端自动构造 API 请求）
2. expect_response 监听 /api/job/search-pc 响应 → 第 1 页
3. 点击"下一页"按钮 → expect_response → 第 2 页起
4. 基于 jobId 去重后返回
"""

import time
import json
import random
import logging
from typing import List, Optional, Callable

from playwright.sync_api import Page
from playwright._impl._errors import TimeoutError as PlaywrightTimeoutError

from .base import BaseCrawler, WafBlocked
from .browser_session import BrowserSession
from .utils import TokenBucket


# ── 常量 ──

CITY_CODES = {
    "北京": "010000", "上海": "020000", "广州": "030200", "深圳": "040000",
    "杭州": "080200", "成都": "090200", "武汉": "180200", "南京": "070200",
    "西安": "200200", "长沙": "250200", "天津": "050000", "重庆": "060000",
    "苏州": "150200", "郑州": "210200", "东莞": "190200",
}

SEARCH_BASE = "https://we.51job.com/pc/search"

# WAF 验证通过后应出现的元素
WAF_SELECTOR = ".joblist-item"

# 翻页按钮候选选择器
NEXT_SELECTORS = [
    "button.btn-next",
    "button:has-text('下一页')",
    ".el-pagination .btn-next",
]


# ── 响应过滤 ──

def _is_search_api(resp) -> bool:
    """判断是否为搜索 API 响应（多重过滤避免误抓）"""
    return (
        "/api/job/search-pc" in resp.url
        and resp.request.method.upper() == "GET"
        and resp.status == 200
        and "json" in (resp.headers.get("content-type", "").lower())
    )


# ── WuyouFetcher ──

class WuyouFetcher(BaseCrawler):
    """前程无忧爬虫（Response 监听 + 点击翻页）"""

    def __init__(self, session: BrowserSession, limiter: TokenBucket,
                 logger: Optional[logging.Logger] = None,
                 randomize: bool = True):
        super().__init__(logger=logger, randomize=randomize)
        self.session = session
        self.limiter = limiter

    # ── 主入口 ──

    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            self.log(f"  ⚠ 未知城市: {city}", level="warning")
            return []

        page = self.session.page

        # WAF 验证
        search_url = f"{SEARCH_BASE}?keyword={keyword}&jobArea={city_code}"
        if not self._verify_waf(page, search_url, keyword, city):
            raise WafBlocked(f"{city}/{keyword}")

        all_jobs: List[dict] = []
        seen_ids: set = set()

        # ── 第 1 页：goto 搜索页 → 监听 API 响应 ──
        try:
            data = self._capture(
                page,
                lambda: page.goto(search_url, wait_until="domcontentloaded", timeout=30000),
                timeout_ms=20000,
            )
            if data:
                all_jobs.extend(data)
                seen_ids.update(j.get("jobId", "") for j in data if j.get("jobId"))
                self.log(f"  [1/{max_pages}] +{len(data)} 条 → 累计 {len(all_jobs)} 条")
        except WafBlocked:
            raise
        except Exception as e:
            self.log(f"  ⚠ [1/{max_pages}] 首页异常: {e}", level="warning")

        # ── 第 2 页起：点击翻页 ──
        for pg in range(2, max_pages + 1):
            try:
                data = self._click_next(page, keyword, city, pg)
            except Exception as e:
                self.log(f"  ⚠ [{pg}/{max_pages}] 翻页异常: {e}", level="warning")
                break

            if not data:
                self.log(f"  ⏹️ [{pg}/{max_pages}] 无响应数据，停止翻页")
                break

            all_jobs.extend(data)
            seen_ids.update(j.get("jobId", "") for j in data if j.get("jobId"))
            self.log(f"  [{pg}/{max_pages}] +{len(data)} 条 → 累计 {len(all_jobs)} 条")

        # ── 去重 ──
        unique = [j for j in all_jobs if j.get("jobId") in seen_ids]
        self.log(f"  🏁 去重完成: {len(all_jobs)} → {len(unique)} 条")
        return unique

    # ── WAF 验证（真失败） ──

    def _verify_waf(self, page: Page, url: str,
                    keyword: str = "", city: str = "",
                    timeout: int = 30) -> bool:
        """导航到搜索页，主动检测 WAF 是否通过

        超时后返回 False（不再 return True 假装通过）。
        """
        self.limiter.acquire()
        self.log(f"  🛡️ WAF 验证: {url[:80]}...")

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            self.log(f"  ⚠ 导航异常（可能是 WAF 页面）: {e}")

        self.log(f"  ⏳ 等待元素 '{WAF_SELECTOR}' 出现（最长 {timeout}s）...")
        for i in range(timeout):
            try:
                count = page.evaluate(
                    f"document.querySelectorAll('{WAF_SELECTOR}').length"
                )
                if count >= 1:
                    self.log(f"  ✅ WAF 通过 (耗时 {i+1}s)")
                    return True
            except Exception:
                pass

            if i > 0 and i % 5 == 0:
                self.save_screenshot(page, f"waf_wait_{i}s", keyword, city)

            time.sleep(1)

        # 超时 → 真失败
        self.save_screenshot(page, "waf_timeout", keyword, city)
        self.log(f"  ❌ WAF 验证超时 {timeout}s，元素 '{WAF_SELECTOR}' 未出现",
                 level="error")
        return False

    # ── 响应捕获 ──

    def _capture(self, page: Page, action: Callable,
                 timeout_ms: int = 15000) -> List[dict]:
        """执行动作（goto/click），确定性等待并捕获 search-pc 响应

        Returns:
            解析后的 job 列表，超时或无数据时返回 []
        """
        self.limiter.acquire()
        try:
            with page.expect_response(_is_search_api, timeout=timeout_ms) as info:
                action()
            resp = info.value
            text = resp.text()
            if not text:
                return []
            data = json.loads(text)
            return _parse_search_json(data)
        except PlaywrightTimeoutError:
            self.log("  ⚠ expect_response 超时", level="debug")
            return []
        except Exception as e:
            self.log(f"  ⚠ _capture 异常: {e}", level="debug")
            return []

    # ── 点击"下一页" ──

    def _click_next(self, page: Page, _keyword: str, _city: str,
                    _page_num: int) -> List[dict]:
        """滚动 + 定位翻页按钮 + 点击 + 捕获响应

        Returns:
            下一页的数据列表，停止翻页时返回 []
        """
        # 1. 滚动到底，触发分页控件渲染
        page.mouse.wheel(0, 20000)
        time.sleep(random.uniform(0.4, 0.9))

        # 2. 定位"下一页"按钮
        btn = None
        for sel in NEXT_SELECTORS:
            try:
                cand = page.wait_for_selector(sel, timeout=3000)
                if cand and cand.is_visible():
                    btn = cand
                    break
            except Exception:
                continue

        if btn is None:
            self.log(f"  ⚠ 未找到翻页按钮", level="debug")
            return []

        # 3. 滚动入视口
        try:
            btn.scroll_into_view_if_needed()
        except Exception:
            pass

        # 4. 判断是否可点击（末页会 disabled）
        try:
            if not btn.is_enabled():
                self.log("  翻页按钮已 disabled，到达末页", level="debug")
                return []
        except Exception:
            return []

        # 5. 点击并捕获响应
        time.sleep(random.uniform(0.5, 1.2))
        return self._capture(page, lambda: btn.click())


# ── JSON 解析（复用旧逻辑） ──

def _parse_search_json(data: dict) -> List[dict]:
    """解析 51job search-pc API 返回的 JSON"""
    if not isinstance(data, dict):
        return []

    resultbody = data.get("resultbody", {}) or {}
    request_id = (resultbody.get("requestId", "")
                  or resultbody.get("job", {}).get("requestId", ""))

    items = None
    for path in (["resultbody", "job", "items"], ["resultbody", "items"],
                 ["data", "items"], ["data", "jobList"]):
        node = data
        try:
            for k in path:
                node = node[k]
            if isinstance(node, list):
                items = node
                break
        except (KeyError, TypeError):
            continue

    if not items:
        return []

    FIELD_MAP = {
        "jobName": ["jobName", "job_name", "title"],
        "companyName": ["companyName", "fullCompanyName", "company_name"],
        "salary": ["provideSalaryString", "salary", "salaryDesc"],
        "cityName": ["jobAreaString", "cityName", "workCity"],
        "area": ["workAreaCode", "area", "district"],
        "degree": ["degreeString", "degree", "eduLevel"],
        "experience": ["workYearString", "experience", "workYear"],
        "companyType": ["companyTypeString", "companyType", "industry"],
        "companySize": ["companySizeString", "companySize", "scale"],
        "jobId": ["jobId", "job_id", "id"],
        "updatedDate": ["updateDateTime", "updatedDate", "publishDate"],
        "jobDetailUrl": ["jobHref", "jobDetailUrl"],
        "tags": ["jobTags", "tags", "skillLabel"],
        "jobDesc": ["jobDescribe", "jobDesc", "description"],
    }

    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        job = {"source": "wuyou", "_request_id": request_id}
        for std_key, aliases in FIELD_MAP.items():
            for alias in aliases:
                val = item.get(alias)
                if val is not None and val != "":
                    job[std_key] = val
                    break
        if not job.get("jobDetailUrl"):
            jid = job.get("jobId", "")
            if jid:
                job["jobDetailUrl"] = f"https://jobs.51job.com/{job.get('cityName', 'all')}/{jid}.html"
        tags = job.get("tags", [])
        if isinstance(tags, str):
            job["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        elif not isinstance(tags, list):
            job["tags"] = []
        results.append(job)
    return results
