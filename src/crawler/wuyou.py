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
    "西安": "200200", "长沙": "190200", "天津": "050000", "重庆": "060000",
    "苏州": "070300", "郑州": "170200", "东莞": "030800",
}

# 苏州 郑州 东莞 长沙

SEARCH_BASE = "https://we.51job.com/pc/search"

# WAF 验证通过后应出现的元素
WAF_SELECTOR = ".joblist-item"

# 翻页按钮候选选择器
NEXT_SELECTORS = [
    "button.btn-next",
    "button:has-text('下一页')",
    ".el-pagination .btn-next",
]

# 站内搜索框候选选择器（CSS 优先，XPath 兜底）
KEYWORD_INPUT_SELECTORS = [
    "#keywordInput",
    "//*[@id='keywordInput']",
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
        # 是否已完成本城市的首次整页导航（过 WAF）。
        # 首关键词走整页 goto，后续关键词走站内搜索框切换，减少整页导航量。
        self._opened = False

    # ── 主入口 ──

    def crawl(self, keyword: str, city: str, max_pages: int = 10) -> List[dict]:
        city_code = CITY_CODES.get(city, "")
        if not city_code:
            self.log(f"  ⚠ 未知城市: {city}", level="warning")
            return []

        page = self.session.page
        search_url = f"{SEARCH_BASE}?keyword={keyword}&jobArea={city_code}"

        all_jobs: List[dict] = []
        seen_ids: set = set()

        # ── 第 1 页 ──
        # 首关键词：整页 goto，同一次导航内完成 WAF 验证 + 捕获第 1 页（合并重复导航）。
        # 后续关键词：站内搜索框切换，不整页刷新，显著降低整页导航量。
        if not self._opened:
            data = self._open_search(page, search_url, keyword, city)
            self._opened = True
        else:
            data = self._switch_keyword(page, keyword, city, search_url)

        added = self._collect(data, all_jobs, seen_ids)
        if added:
            self.log(f"  [1/{max_pages}] +{added} 条 → 累计 {len(all_jobs)} 条")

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

            added = self._collect(data, all_jobs, seen_ids)
            if added == 0:
                self.log(f"  ⏹️ [{pg}/{max_pages}] 全为重复数据，停止翻页")
                break
            self.log(f"  [{pg}/{max_pages}] +{added} 条 → 累计 {len(all_jobs)} 条")

        self.log(f"  🏁 完成: {len(all_jobs)} 条")
        return all_jobs

    @staticmethod
    def _collect(data: List[dict], all_jobs: List[dict], seen_ids: set) -> int:
        """按 jobId 去重收集，返回本次新增条数"""
        added = 0
        for j in data:
            jid = j.get("jobId", "")
            if jid and jid in seen_ids:
                continue
            if jid:
                seen_ids.add(jid)
            all_jobs.append(j)
            added += 1
        return added

    # ── 首次进入：整页导航 + WAF + 第 1 页（合并导航） ──

    def _open_search(self, page: Page, url: str,
                     keyword: str = "", city: str = "",
                     timeout_ms: int = 35000) -> List[dict]:
        """首次进入城市：单次整页导航内完成 WAF 验证与第 1 页捕获。

        WAF 通过的判据 = 前端真的发出了 search-pc 请求并返回数据；
        超时无响应且页面无结果元素 → 真失败（截图 + 抛 WafBlocked）。
        """
        self.limiter.acquire()
        self.log(f"  🛡️ 首次导航 + WAF: {url[:80]}...")
        try:
            with page.expect_response(_is_search_api, timeout=timeout_ms) as info:
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                except Exception as e:
                    self.log(f"  ⚠ 导航异常（可能是 WAF 页面）: {e}")
            resp = info.value
        except PlaywrightTimeoutError:
            # 没等到 API 响应：用结果元素兜底判断 WAF 是否其实已通过
            if self._waf_element_present(page):
                self.log("  ⚠ 未捕获首页响应，但页面已渲染，继续翻页", level="warning")
                return []
            self.save_screenshot(page, "waf_timeout", keyword, city)
            self.log("  ❌ WAF 验证失败（超时无响应）", level="error")
            raise WafBlocked(f"{city}/{keyword}")
        self.log("  ✅ WAF 通过（首页响应已捕获）")
        return self._parse_resp(resp)

    # ── 后续关键词：站内搜索框切换（不整页刷新） ──

    def _switch_keyword(self, page: Page, keyword: str, city: str,
                        fallback_url: str, timeout_ms: int = 20000) -> List[dict]:
        """站内切换关键词：定位搜索框 → 清空输入 → 回车 → 捕获响应。

        找不到搜索框或无响应时，回退整页导航 `_open_search`。
        """
        inp = self._locate(page, KEYWORD_INPUT_SELECTORS)
        if inp is None:
            self.log("  ⚠ 未找到搜索框 #keywordInput，回退整页导航", level="warning")
            return self._open_search(page, fallback_url, keyword, city)

        self.limiter.acquire()
        self.log(f"  🔁 站内切换关键词: {keyword}")
        try:
            with page.expect_response(_is_search_api, timeout=timeout_ms) as info:
                inp.click()
                inp.fill("")
                time.sleep(random.uniform(0.2, 0.5))
                inp.fill(keyword)
                time.sleep(random.uniform(0.3, 0.7))
                page.keyboard.press("Enter")
            resp = info.value
        except PlaywrightTimeoutError:
            # 可能 WAF 二次挑战，或搜索未触发请求
            if not self._waf_element_present(page):
                self.save_screenshot(page, "switch_waf", keyword, city)
                self.log("  ❌ 站内切换后 WAF 拦截", level="error")
                raise WafBlocked(f"{city}/{keyword}")
            self.log("  ⚠ 站内切换无响应，回退整页导航", level="warning")
            return self._open_search(page, fallback_url, keyword, city)
        return self._parse_resp(resp)

    # ── 辅助 ──

    def _locate(self, page: Page, selectors: List[str], timeout: int = 3000):
        """按候选选择器（CSS / XPath）依次定位首个可见元素"""
        for sel in selectors:
            try:
                el = page.wait_for_selector(sel, timeout=timeout)
                if el and el.is_visible():
                    return el
            except Exception:
                continue
        return None

    def _waf_element_present(self, page: Page) -> bool:
        """页面是否已出现结果元素（WAF 实际已通过的旁证）"""
        try:
            return page.evaluate(
                f"document.querySelectorAll('{WAF_SELECTOR}').length"
            ) >= 1
        except Exception:
            return False

    @staticmethod
    def _parse_resp(resp) -> List[dict]:
        """从响应对象解析 job 列表"""
        try:
            text = resp.text()
            return _parse_search_json(json.loads(text)) if text else []
        except Exception:
            return []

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
        time.sleep(random.uniform(1.4, 1.3))

        # 2. 定位"下一页"按钮
        btn = self._locate(page, NEXT_SELECTORS)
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
