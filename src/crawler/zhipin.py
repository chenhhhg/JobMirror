"""BOSS 直聘爬虫：基于 Playwright，优先监听 API 响应获取数据"""

import time
import json
import logging
from typing import List, Optional
from urllib.parse import quote

from playwright.sync_api import sync_playwright

from .base import BaseCrawler
from .utils import RateLimiter


# BOSS 直聘城市代码
CITY_CODES = {
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280100",
    "深圳": "101280600",
    "杭州": "101210100",
    "成都": "101270100",
    "武汉": "101200100",
    "南京": "101190100",
    "西安": "101110100",
    "长沙": "101250100",
    "天津": "101030100",
    "重庆": "101040100",
    "苏州": "101190400",
    "郑州": "101180100",
    "东莞": "101281600",
}

SEARCH_URL = "https://www.zhipin.com/web/geek/job?city={city_code}&query={keyword}&page={page}"

# BOSS 直聘搜索相关的 API 路径关键词
API_PATTERNS = [
    "/wapi/zpgeek/search/joblist.json",
    "/wapi/zpgeek/recommend/job/recommendation",
    "/wapi/zpgeek/search/searchrecommend",
    "/api/job/search",
    "/wapi/zpcommon/search/jobList",
]


class ZhipinCrawler(BaseCrawler):
    """BOSS 直聘爬虫（Playwright + API 优先）

    核心逻辑：
    1. 优先监听搜索 API 返回的 JSON 数据
    2. 如果 API 无响应（被屏蔽等），返回空数据（DOM 兜底未实现）
    """

    def __init__(self, delay: float = 6.0, max_retries: int = 3,
                 logger: logging.Logger = None,
                 proxy: Optional[str] = None,
                 randomize: bool = True):
        super().__init__(delay, max_retries, logger, proxy, randomize)
        self.rate_limiter = RateLimiter(min_interval=delay)

    def fetch_list(self, keyword: str, city: str, page: int = 1) -> List[dict]:
        """通过 Playwright 搜索页面，拦截 API 响应"""
        city_code = CITY_CODES.get(city, "101010100")
        url = SEARCH_URL.format(
            city_code=city_code,
            keyword=quote(keyword),
            page=page,
        )

        self.rate_limiter.wait()

        with sync_playwright() as p:
            browser, ctx = self.new_browser_context(p)
            page_ctx = ctx.new_page()

            captured_data = []

            def on_response(response):
                """拦截 BOSS 搜索相关的 API 响应"""
                resp_url = response.url
                # 检查是否匹配已知 API 路径
                matched = any(p in resp_url for p in API_PATTERNS)
                if not matched:
                    return

                try:
                    content_type = response.headers.get("content-type", "")
                    if "json" in content_type.lower():
                        text = response.text()
                        jobs = _parse_zhipin_json(text, source="zhipin")
                        if not jobs:
                            self.log(f"  ⚠ BOSS API 返回空数据（可能被反爬拦截或搜索结果为空）")
                        captured_data.extend(jobs)
                except Exception as e:
                    self.log(f"  ⚠ 解析 BOSS API 响应失败: {e}", level="warning")

            page_ctx.on("response", on_response)

            try:
                self.log(f"  → 导航至 BOSS 搜索页")
                page_ctx.goto(url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)
                self.log(f"  → 页面加载完成，累计 {len(captured_data)} 条")

                # 页面加载成功但无数据 → 截图
                if len(captured_data) == 0:
                    self.save_screenshot(page_ctx, "zero_records", keyword, city, page)
            except Exception as e:
                self.log(f"  ⚠ 页面加载异常: {e}", level="warning")
                self.save_screenshot(page_ctx, "page_load_error", keyword, city, page)

            browser.close()

        # 去重（基于 jobId）
        if captured_data:
            seen = set()
            unique = []
            for j in captured_data:
                jid = j.get("jobId", "") or json.dumps(j, ensure_ascii=False)
                if jid not in seen:
                    seen.add(jid)
                    unique.append(j)
            captured_data = unique

        return captured_data

    def fetch_detail(self, url: str) -> Optional[dict]:
        """BOSS 的 API 响应通常包含大部分字段，详情页数据暂略"""
        return None

    def crawl(self, keyword: str, city: str, max_pages: int = 2) -> List[dict]:
        all_jobs = []
        for page_num in range(1, max_pages + 1):
            self.log(f"  [{page_num}/{max_pages}] 开始爬取...")
            jobs = self.fetch_list(keyword, city, page_num)
            if not jobs:
                self.log(f"  [{page_num}/{max_pages}] ⏹️ 无更多数据")
                break
            all_jobs.extend(jobs)
            self.log(f"  [{page_num}/{max_pages}] +{len(jobs)} 条 → 累计 {len(all_jobs)} 条")
            time.sleep(self.delay)

        self.log(f"  🏁 爬取完成: 共 {len(all_jobs)} 条")
        return all_jobs


# ═══════════════════════════════════════
# JSON 解析工具函数
# ═══════════════════════════════════════

def _parse_zhipin_json(text: str, source: str = "zhipin") -> List[dict]:
    """解析 BOSS 直聘搜索 API 返回的 JSON"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    # BOSS 的响应结构通常是: { "code": 200, "data": { "list": [...] } }
    # 或 { "code": 200, "zpData": { "list": [...] } }
    root = data if isinstance(data, dict) else {}

    # 检查 code
    code = root.get("code", 200)
    if code != 200:
        return []

    # 取数据体
    body = root.get("data") or root.get("zpData") or root
    if not isinstance(body, dict):
        return []

    # 找列表
    items = None
    for list_key in ("list", "items", "jobList", "jobs", "resultList"):
        items = body.get(list_key)
        if isinstance(items, list) and len(items) > 0:
            break

    if items is None:
        return []

    FIELD_ALIAS = {
        "jobName": ["jobName", "job_name", "jobname", "positionName", "position_name", "title"],
        "companyName": ["companyName", "company_name", "companyname", "brandName", "brand_name", "company"],
        "salary": ["salary", "salaryDesc", "salary_desc", "provideSalary", "salaryRange", "salary_raw"],
        "cityName": ["cityName", "city_name", "city", "workCity", "work_city"],
        "area": ["area", "district", "workArea", "work_area", "businessDistrict", "businessZone"],
        "degree": ["degree", "education", "educationLevel", "eduLevel", "requireDegree"],
        "experience": ["experience", "workExperience", "exp", "requireExperience", "workYear", "jobExperience"],
        "companyType": ["companyType", "company_type", "industry", "industryType", "industry_field", "industryName"],
        "companySize": ["companySize", "company_size", "scale", "brandScale", "brandScaleName", "scaleName", "peopleCount"],
        "brandStage": ["brandStage", "brandStageName", "fundingStage", "funding_stage", "financeStage", "stageName"],
        "jobId": ["jobId", "job_id", "id", "encryptJobId", "securityId"],
        "updatedDate": ["updatedDate", "updateDate", "updated_date", "publishDate", "publish_date", "pubDate", "lastModified"],
        "jobDetailUrl": ["jobDetailUrl", "job_detail_url", "jobUrl", "job_url", "link", "source_url"],
        "tags": ["tags", "skillLabel", "skill_labels", "skillTag", "skill_tag", "skills", "skillNames", "skillLables"],
        "jobDesc": ["jobDesc", "job_desc", "jobDescription", "job_description", "description", "detail"],
    }

    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        job = {"source": source}
        for standard_key, aliases in FIELD_ALIAS.items():
            for alias in aliases:
                val = item.get(alias)
                if val is not None and val != "":
                    job[standard_key] = val
                    break

        # source_url
        if not job.get("source_url"):
            jid = job.get("jobId", "")
            if jid:
                job["source_url"] = f"https://www.zhipin.com/job_detail/{jid}.html"

        # tags 统一为列表
        tags = job.get("tags", [])
        if isinstance(tags, str):
            job["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        elif isinstance(tags, list):
            job["tags"] = tags
        else:
            job["tags"] = []

        results.append(job)

    return results
