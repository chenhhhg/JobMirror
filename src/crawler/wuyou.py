"""前程无忧爬虫：基于 Playwright，监听 /api/job/search-pc API 响应获取数据

翻页方式：
- 第1页：URL 导航
- 第2页起：点击"下一页"按钮触发 SPA 翻页
"""

import time
import json
from typing import List, Optional
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

from .base import BaseCrawler
from .utils import RateLimiter


# 城市代码（与 we.51job.com 搜索端一致）
CITY_CODES = {
    "北京": "010000",
    "上海": "020000",
    "广州": "030200",
    "深圳": "040000",
    "杭州": "080200",
    "成都": "090200",
    "武汉": "180200",
    "南京": "070200",
    "西安": "200200",
    "长沙": "250200",
    "天津": "050000",
    "重庆": "060000",
    "苏州": "150200",
    "郑州": "210200",
    "东莞": "190200",
}

SEARCH_BASE = "https://we.51job.com/pc/search"

# 翻页按钮选择器（优先精确路径，兜底简化版）
NEXT_PAGE_SELECTORS = [
    "#app > div > div.post.search-bg > div > div > div.search-containter > div.j_result > div > div:nth-child(2) > div > div.bottom-page > div > div > div > button.btn-next",
    "button.btn-next",
    "button:has-text('下一页')",
]


class WuyouCrawler(BaseCrawler):
    """前程无忧爬虫（Playwright + API 监听 + 点击翻页）"""

    def __init__(self, delay: float = 5.0, max_retries: int = 3):
        super().__init__(delay, max_retries)
        self.rate_limiter = RateLimiter(min_interval=delay)

    @staticmethod
    def _build_search_url(keyword: str, city_code: str) -> str:
        """构造搜索 URL（仅用于第1页，不带 page 参数）"""
        params = {"keyword": keyword, "jobArea": city_code}
        return f"{SEARCH_BASE}?{urlencode(params)}"

    def _create_context(self, p):
        """创建浏览器上下文，统一配置"""
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
        )
        return browser, context

    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        """单页获取（仅用于独立调用，不参与翻页流程）
        
        Note: crawl() 已接管翻页逻辑，此方法保留供单页测试用。
        """
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            return []
        url = self._build_search_url(keyword, city_code)
        self.rate_limiter.wait()

        with sync_playwright() as p:
            browser, context = self._create_context(p)
            page = context.new_page()
            captured = []

            def on_response(response):
                if "/api/job/search-pc" in response.url and "GET" in response.request.method.upper():
                    try:
                        ct = response.headers.get("content-type", "")
                        if "json" in ct.lower():
                            jobs = _parse_search_json(response.text(), source="wuyou")
                            captured.extend(jobs)
                    except Exception:
                        pass

            page.on("response", on_response)
            try:
                with page.expect_response(
                    lambda r: "/api/job/search-pc" in r.url and r.status == 200,
                    timeout=20000,
                ):
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(1000)
            except Exception as e:
                print(f"  ⚠ 异常: {e}")

            browser.close()
        return captured

    def fetch_detail(self, url: str) -> Optional[dict]:
        return None

    def crawl(self, keyword: str, city: str, max_pages: int = 10, wait_time=500) -> List[dict]:
        """爬取指定城市/关键词的多页数据
        
        核心流程：
        1. 打开 Playwright 浏览器
        2. 第1页: URL 导航 → 拦截 API → 提取数据
        3. 第2页起: 点击"下一页"按钮 → 拦截 API → 提取数据
        4. 基于 jobId 去重（防止同一响应被多次拦截）
        """
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            return []

        url = self._build_search_url(keyword, city_code)
        all_jobs: List[dict] = []

        with sync_playwright() as p:
            browser, context = self._create_context(p)
            pw_page = context.new_page()

            # ── 全局 API 响应拦截 ──
            captured_page_data: List[dict] = []

            def on_response(response):
                if "/api/job/search-pc" in response.url and "GET" in response.request.method.upper():
                    try:
                        ct = response.headers.get("content-type", "")
                        if "json" in ct.lower():
                            jobs = _parse_search_json(response.text(), source="wuyou")
                            captured_page_data.extend(jobs)
                    except Exception as e:
                        print(f"  ⚠ 解析 API 响应失败: {e}")

            pw_page.on("response", on_response)

            # ══════════════════════════════════
            # 第1页：URL 导航
            # ══════════════════════════════════
            self.rate_limiter.wait()
            print(f"  → 第1页 导航至: {url}")
            try:
                with pw_page.expect_response(
                    lambda r: "/api/job/search-pc" in r.url and r.status == 200,
                    timeout=20000,
                ):
                    pw_page.goto(url, wait_until="domcontentloaded", timeout=30000)
                # 额外等待可能的后续请求
                pw_page.wait_for_timeout(wait_time)
            except Exception as e:
                print(f"  ⚠ 第1页加载异常: {e}")

            if captured_page_data:
                all_jobs.extend(captured_page_data)
                print(f"  → 第1页: {len(captured_page_data)} 条")
            else:
                print(f"  → 第1页: 无数据")

            # ══════════════════════════════════
            # 第2页起：点击翻页按钮
            # ══════════════════════════════════
            for page_num in range(2, max_pages + 1):
                print(f"  → 第{page_num}页 点击翻页...")

                # 找翻页按钮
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
                    print(f"  → 没有更多页面（找不到可点击的下一页按钮）")
                    break

                # 点击按钮并等待 API 响应
                try:
                    captured_page_data = []
                    with pw_page.expect_response(
                        lambda r: "/api/job/search-pc" in r.url and r.status == 200,
                        timeout=20000,
                    ):
                        next_btn.click()
                    pw_page.wait_for_timeout(wait_time)

                    if captured_page_data:
                        all_jobs.extend(captured_page_data)
                        print(f"  → 第{page_num}页: {len(captured_page_data)} 条，累计 {len(all_jobs)} 条")
                    else:
                        print(f"  → 第{page_num}页: 无新数据（可能已到最后一页）")
                        break

                except Exception as e:
                    print(f"  ⚠ 第{page_num}页翻页异常: {e}")
                    break

                time.sleep(self.delay)

            browser.close()

        # 最终去重（基于 jobId）
        seen_job_ids = set()
        unique = []
        for j in all_jobs:
            jid = j.get("jobId", "")
            if jid and jid not in seen_job_ids:
                seen_job_ids.add(jid)
                unique.append(j)

        print(f"[前程无忧] 完成: {city} - '{keyword}'，共 {len(unique)} 条（去重后）")
        return unique


# ═══════════════════════════════════════
# JSON 解析工具函数
# ═══════════════════════════════════════

def _parse_search_json(text: str, source: str = "wuyou") -> List[dict]:
    """解析 /api/job/search-pc 返回的 JSON"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    # 提取请求级 requestId
    request_id = ""
    resultbody = data.get("resultbody", {})
    if isinstance(resultbody, dict):
        request_id = resultbody.get("requestId", "") or resultbody.get("job", {}).get("requestId", "")

    # 定位职位列表
    items = None
    for path in (
        ["resultbody", "job", "items"],
        ["resultbody", "items"],
        ["job", "items"],
        ["data", "items"],
        ["data", "jobList"],
    ):
        node = data
        try:
            for key in path:
                node = node[key]
            if isinstance(node, list):
                items = node
                break
        except (KeyError, TypeError):
            continue

    if not items:
        return []

    results = []
    for item in items:
        if not isinstance(item, dict):
            continue

        job = {"source": source, "_request_id": request_id}

        # 字段提取（优先实际返回的字段名）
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

        for std_key, aliases in FIELD_MAP.items():
            for alias in aliases:
                val = item.get(alias)
                if val is not None and val != "":
                    job[std_key] = val
                    break

        # URL 兜底
        if not job.get("jobDetailUrl"):
            jid = job.get("jobId", "")
            if jid:
                job["jobDetailUrl"] = f"https://jobs.51job.com/{job.get('cityName', 'all')}/{jid}.html"

        # tags 统一为列表
        tags = job.get("tags", [])
        if isinstance(tags, str):
            job["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        elif not isinstance(tags, list):
            job["tags"] = []

        results.append(job)

    return results
