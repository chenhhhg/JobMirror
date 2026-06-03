"""前程无忧爬虫：Playwright + API 监听 + 点击翻页

流程：
1. crawl() 管理浏览器生命周期，打开一次浏览器
2. 全局 on_response 监听 /api/job/search-pc，解析 JSON
3. 第1页：URL 导航 → on_response 自然捕获数据
4. 第2页起：点击"下一页"按钮 → on_response 自然捕获数据
5. 最终基于 jobId 去重
"""

import time
import json
import logging
from typing import List, Optional
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

from .base import BaseCrawler
from .utils import RateLimiter


CITY_CODES = {
    "北京": "010000", "上海": "020000", "广州": "030200", "深圳": "040000",
    "杭州": "080200", "成都": "090200", "武汉": "180200", "南京": "070200",
    "西安": "200200", "长沙": "250200", "天津": "050000", "重庆": "060000",
    "苏州": "150200", "郑州": "210200", "东莞": "190200",
}

SEARCH_BASE = "https://we.51job.com/pc/search"

NEXT_PAGE_SELECTORS = [
    "#app > div > div.post.search-bg > div > div > div.search-containter > div.j_result > div > div:nth-child(2) > div > div.bottom-page > div > div > div > button.btn-next",
    "button.btn-next",
    "button:has-text('下一页')",
]

WAIT_TIME = 1000 # 1s


class WuyouCrawler(BaseCrawler):
    """前程无忧爬虫"""

    def __init__(self, delay: float = 5.0, max_retries: int = 3,
                 logger: logging.Logger = None,
                 proxy: Optional[str] = None,
                 randomize: bool = True):
        super().__init__(delay, max_retries, logger, proxy, randomize)
        self.rate_limiter = RateLimiter(min_interval=delay)

    @staticmethod
    def _build_search_url(keyword: str, city_code: str) -> str:
        params = {"keyword": keyword, "jobArea": city_code}
        return f"{SEARCH_BASE}?{urlencode(params)}"

    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        """单页测试用，不参与翻页流程"""
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            return []
        url = self._build_search_url(keyword, city_code)
        self.rate_limiter.wait()
        with sync_playwright() as p:
            browser, ctx = self.new_browser_context(p)
            page = ctx.new_page()
            captured = []
            page.on("response", lambda resp: (
                captured.extend(_parse_search_json(resp.text(), "wuyou"))
                if "/api/job/search-pc" in resp.url
                   and resp.request.method.upper() == "GET"
                   and "json" in resp.headers.get("content-type", "").lower()
                else None
            ))
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(WAIT_TIME)
            except Exception as e:
                self.log(f"  ⚠ 异常: {e}", level="warning")
            browser.close()
        return captured

    def fetch_detail(self, url: str) -> Optional[dict]:
        return None

    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        """爬取指定城市/关键词的多页数据"""
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            return []

        url = self._build_search_url(keyword, city_code)
        all_jobs: List[dict] = []

        with sync_playwright() as p:
            browser, ctx = self.new_browser_context(p)
            pw_page = ctx.new_page()

            # 全局监听：所有页面的 API 响应都走同一个回调
            def on_response(response):
                if "/api/job/search-pc" in response.url and response.request.method.upper() == "GET":
                    try:
                        if "json" in response.headers.get("content-type", "").lower():
                            all_jobs.extend(_parse_search_json(response.text(), "wuyou"))
                    except Exception as e:
                        self.log(f"  ⚠ 解析 API 响应失败: {e}", level="warning")

            pw_page.on("response", on_response)

            # ═══════════════════════
            # 第1页：URL 导航
            # ═══════════════════════
            self.rate_limiter.wait()
            self.log(f"  [1/{max_pages}] 导航至: {url}")
            try:
                pw_page.goto(url, wait_until="domcontentloaded", timeout=30000)
                pw_page.wait_for_timeout(WAIT_TIME)
                self.log(f"  [1/{max_pages}] 响应 → 累计 {len(all_jobs)} 条")
            except Exception as e:
                self.log(f"  [1/{max_pages}] ⚠ 加载异常: {e}", level="warning")
                self.save_screenshot(pw_page, "page1_load_error", keyword, city, 1)

            # ═══════════════════════
            # 第2页起：点击翻页
            # ═══════════════════════
            for page_num in range(2, max_pages + 1):
                self.log(f"  [{page_num}/{max_pages}] 点击翻页...")
                prev_count = len(all_jobs)

                next_btn = None
                for selector in NEXT_PAGE_SELECTORS:
                    try:
                        btn = pw_page.wait_for_selector(selector, timeout=3000)
                        if btn and btn.is_enabled():
                            next_btn = btn
                            break
                    except Exception:
                        continue

                if not next_btn:
                    self.log(f"  ⏹️ 停止：找不到可点的下一页按钮")
                    self.save_screenshot(pw_page, "no_next_btn", keyword, city, page_num)
                    break

                try:
                    next_btn.click()

                    pw_page.wait_for_timeout(WAIT_TIME)

                    if len(all_jobs) == prev_count:
                        self.log(f"  [{page_num}/{max_pages}] ⏹️ 无新数据，可能已到最后一页")
                        self.save_screenshot(pw_page, "zero_records", keyword, city, page_num)
                        break
                    self.log(f"  [{page_num}/{max_pages}] +{len(all_jobs) - prev_count} 条 → 累计 {len(all_jobs)} 条")
                except Exception as e:
                    self.log(f"  [{page_num}/{max_pages}] ⚠ 翻页异常: {e}", level="warning")
                    self.save_screenshot(pw_page, "click_error", keyword, city, page_num)
                    break

                time.sleep(self.delay)

            browser.close()

        # 基于 jobId 去重
        seen = set()
        unique = []
        for j in all_jobs:
            jid = j.get("jobId", "")
            if jid and jid not in seen:
                seen.add(jid)
                unique.append(j)

        self.log(f"  🏁 去重完成: {len(all_jobs)} → {len(unique)} 条")
        if len(unique) == 0:
            self.log(f"  ⚠ 注意：最终有效数据为 0，可能爬取被反爬机制拦截")
        return unique


# ═══════════════════════════════════════
# JSON 解析
# ═══════════════════════════════════════

def _parse_search_json(text: str, source: str = "wuyou") -> List[dict]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    resultbody = data.get("resultbody", {}) or {}
    request_id = resultbody.get("requestId", "") or resultbody.get("job", {}).get("requestId", "")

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
        job = {"source": source, "_request_id": request_id}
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
