"""BOSS 直聘爬虫（Layer 3）：Response 监听 + 点击翻页

流程：
1. goto 搜索页 HTML（前端自动构造 API 请求）
2. expect_response 监听 /wapi/zpgeek/search/joblist.json 响应 → 第 1 页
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
    "北京": "101010100", "上海": "101020100", "广州": "101280100",
    "深圳": "101280600", "杭州": "101210100", "成都": "101270100",
    "武汉": "101200100", "南京": "101190100", "西安": "101110100",
    "长沙": "101250100", "天津": "101030100", "重庆": "101040100",
    "苏州": "101190400", "郑州": "101180100", "东莞": "101281600",
}

SEARCH_URL = "https://www.zhipin.com/web/geek/job"

# WAF 验证通过后应出现的元素
WAF_SELECTOR = ".job-list-box"

# 翻页按钮候选选择器
NEXT_SELECTORS = [
    ".job-list-box .next-btn",
    "a.next",
    "button:has-text('下一页')",
    ".page-next",
]


# ── 响应过滤 ──

def _is_search_api(resp) -> bool:
    """判断是否为 BOSS 搜索 API 响应"""
    return (
        "/wapi/zpgeek/search/joblist.json" in resp.url
        and resp.request.method.upper() == "GET"
        and resp.status == 200
        and "json" in (resp.headers.get("content-type", "").lower())
    )


# ── ZhipinFetcher ──

class ZhipinFetcher(BaseCrawler):
    """BOSS 直聘爬虫（Response 监听 + 点击翻页）"""

    def __init__(self, session: BrowserSession, limiter: TokenBucket,
                 logger: Optional[logging.Logger] = None,
                 randomize: bool = True):
        super().__init__(logger=logger, randomize=randomize)
        self.session = session
        self.limiter = limiter

    # ── 主入口 ──

    def crawl(self, keyword: str, city: str, max_pages: int = 5) -> List[dict]:
        city_code = CITY_CODES.get(city, "101010100")
        if not city_code:
            self.log(f"  ⚠ 未知城市: {city}", level="warning")
            return []

        page = self.session.page

        # WAF 验证
        search_url = f"{SEARCH_URL}?city={city_code}&query={keyword}&page=1"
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

        self.save_screenshot(page, "waf_timeout", keyword, city)
        self.log(f"  ❌ WAF 验证超时 {timeout}s，元素 '{WAF_SELECTOR}' 未出现",
                 level="error")
        return False

    # ── 响应捕获 ──

    def _capture(self, page: Page, action: Callable,
                 timeout_ms: int = 15000) -> List[dict]:
        self.limiter.acquire()
        try:
            with page.expect_response(_is_search_api, timeout=timeout_ms) as info:
                action()
            resp = info.value
            text = resp.text()
            if not text:
                return []
            data = json.loads(text)
            return _parse_zhipin_json(data)
        except PlaywrightTimeoutError:
            self.log("  ⚠ expect_response 超时", level="debug")
            return []
        except Exception as e:
            self.log(f"  ⚠ _capture 异常: {e}", level="debug")
            return []

    # ── 点击"下一页" ──

    def _click_next(self, page: Page, _keyword: str, _city: str,
                    _page_num: int) -> List[dict]:
        # 1. 滚动到底
        page.mouse.wheel(0, 20000)
        time.sleep(random.uniform(0.4, 0.9))

        # 2. 定位翻页按钮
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

        try:
            btn.scroll_into_view_if_needed()
        except Exception:
            pass

        try:
            if not btn.is_enabled():
                self.log("  翻页按钮已 disabled，到达末页", level="debug")
                return []
        except Exception:
            return []

        time.sleep(random.uniform(0.5, 1.2))
        return self._capture(page, lambda: btn.click())


# ── JSON 解析（复用旧逻辑） ──

def _parse_zhipin_json(data: dict) -> List[dict]:
    """解析 BOSS 直聘搜索 API 返回的 JSON"""
    if not isinstance(data, dict):
        return []

    code = data.get("code", 200)
    if code != 200:
        return []

    body = data.get("data") or data.get("zpData") or data
    if not isinstance(body, dict):
        return []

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
        job = {"source": "zhipin"}
        for standard_key, aliases in FIELD_ALIAS.items():
            for alias in aliases:
                val = item.get(alias)
                if val is not None and val != "":
                    job[standard_key] = val
                    break
        if not job.get("jobDetailUrl"):
            jid = job.get("jobId", "")
            if jid:
                job["jobDetailUrl"] = f"https://www.zhipin.com/job_detail/{jid}.html"
        tags = job.get("tags", [])
        if isinstance(tags, str):
            job["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        elif isinstance(tags, list):
            job["tags"] = tags
        else:
            job["tags"] = []
        results.append(job)
    return results
