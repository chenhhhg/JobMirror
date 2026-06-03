"""前程无忧爬虫：基于 Playwright，监听 /api/job/search-pc API 响应获取数据"""

import re
import time
import json
from typing import List, Optional
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright
from xgboost.testing.data import joblib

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


class WuyouCrawler(BaseCrawler):
    """前程无忧爬虫（Playwright + API 监听）

    核心逻辑：
    1. 访问搜索页 URL，页面加载时自动请求 /api/job/search-pc
    2. 通过 Playwright 的 route 或 on_response 拦截该 API 的 JSON 响应
    3. 从 JSON 中提取完整的职位信息
    """

    def __init__(self, delay: float = 5.0, max_retries: int = 3):
        super().__init__(delay, max_retries)
        self.rate_limiter = RateLimiter(min_interval=delay)

    @staticmethod
    def _build_search_url(keyword: str, city_code: str, page: int = 1) -> str:
        """构造搜索 URL"""
        params = {
            "keyword": keyword,
            "jobArea": city_code,
            "page": str(page),
        }
        return f"{SEARCH_BASE}?{urlencode(params)}"

    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            return []

        url = self._build_search_url(keyword, city_code, page)
        self.rate_limiter.wait()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1920, "height": 1080},
            )
            page = context.new_page()

            captured_data = []

            def on_response(response):
                resp_url = response.url
                if "/api/job/search-pc" in resp_url and response.request.method.upper() == "GET":
                    try:
                        content_type = response.headers.get("content-type", "")
                        if "json" in content_type.lower():
                            text = response.text()
                            jobs = _parse_search_json(text, source="wuyou")
                            captured_data.extend(jobs)
                    except Exception as e:
                        print(f"  ⚠ 解析 API 响应失败: {e}")

            page.on("response", on_response)

            try:
                print(f"  → 导航至: {url}")
                # 使用 expect_response 精准等待目标 API，避免重复 goto
                with page.expect_response(
                        lambda resp: "/api/job/search-pc" in resp.url and resp.status == 200,
                        timeout=15000
                ):
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)

                # 让可能存在的第二个请求（预加载等）也进入回调
                page.wait_for_timeout(1000)
            except Exception as e:
                print(f"  ⚠ 页面加载或等待 API 异常: {e}")

            browser.close()

            return captured_data
    def fetch_detail(self, url: str) -> Optional[dict]:
        """前程无忧的 API 响应已包含完整字段，详情页不再需要"""
        return None

    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        """爬取指定城市/关键词的多页数据"""
        all_jobs = []
        for page_num in range(1, max_pages + 1):
            print(f"[前程无忧] {city} - '{keyword}' 第 {page_num}/{max_pages} 页...")
            jobs = self.fetch_list(keyword, city, page_num)
            if not jobs:
                print(f"  → 无更多数据，停止")
                break
            all_jobs.extend(jobs)
            print(f"  → 获取 {len(jobs)} 条，累计 {len(all_jobs)} 条")
            time.sleep(self.delay)

        # 基于 jobId 去重
        seen = set()
        unique = []
        for j in all_jobs:
            jid = j.get("jobId", "")
            if not jid:
                print(f"jid不存在: {j}")
            if jid not in seen:
                seen.add(jid)
                unique.append(j)
        print(f"[前程无忧] 完成: {city} - '{keyword}'，共 {len(unique)} 条（去重后）")
        return unique


# ═══════════════════════════════════════
# JSON 解析工具函数
# ═══════════════════════════════════════

def _extract_url_param(url: str, key: str) -> str:
    """从 URL 中提取查询参数"""
    m = re.search(rf"[?&]{key}=([^&]+)", url)
    return m.group(1) if m else ""

def _parse_search_json(text: str, source: str = "wuyou") -> List[dict]:
    """解析 /api/job/search-pc 返回的 JSON，提取职位信息，并附加请求级 requestId"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    # 提取请求级 requestId（来自顶层 resultbody.requestId）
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

    # 字段别名表（针对前程无忧实际返回的字段）
    FIELD_ALIAS = {
        "jobName": ["jobName", "job_name", "title"],
        "companyName": ["companyName", "fullCompanyName", "company_name"],
        "salary": ["provideSalaryString", "salary", "salaryDesc"],
        "cityName": ["jobAreaString", "cityName", "city", "workCity"],
        "area": ["workAreaCode", "area", "district"],
        "degree": ["degreeString", "degree", "eduLevel"],
        "experience": ["workYearString", "experience", "workYear"],
        "companyType": ["companyTypeString", "companyType", "industry"],
        "companySize": ["companySizeString", "companySize", "scale"],
        "jobId": ["jobId", "job_id", "id"],
        "updatedDate": ["updateDateTime", "updatedDate", "publishDate"],
        "jobDetailUrl": ["jobHref", "jobDetailUrl", "source_url"],
        "tags": ["jobTags", "tags", "skillLabel"],
        "jobDesc": ["jobDescribe", "jobDesc", "description"],
        # 额外保留原始字段（方便后续扩展）
        "fullCompanyName": ["fullCompanyName"],
        "hrName": ["hrName"],
        "hrPosition": ["hrPosition"],
    }

    results = []
    for item in items:
        if not isinstance(item, dict):
            continue

        job = {
            "source": source,
            "_request_id": request_id,  # 注入请求级 ID，供后续去重
        }

        for standard_key, aliases in FIELD_ALIAS.items():
            for alias in aliases:
                val = item.get(alias)
                if val is not None and val != "":
                    job[standard_key] = val
                    break

        # 构造 URL 兜底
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
        else:
            job["tags"] = tags

        results.append(job)

    return results

if __name__ == "__main__":
    crawler = WuyouCrawler(delay=5)
    data = crawler.crawl("Python", "北京", max_pages=1)
    print(f"获取 {len(data)} 条")
    if data:
        print(json.dumps(data[0], ensure_ascii=False, indent=2))
