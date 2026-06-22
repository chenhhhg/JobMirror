# 爬虫重构技术方案 — 三层架构 + Response 监听翻页

> 日期：2026-06-04
> 状态：设计定稿，待实施
> 前置文档：`refactor_plan.md`（上一版"全局单例 + JS fetch"方案，本方案为其修正与替代）

---

## 一、背景与目标

### 1.1 当前痛点（实测）

1. **进程卡死**：WAF 能过，但常出现"浏览器已关闭 → `js_fetch` 一直失败 → 自愈重启也失败 → 整个进程卡死"。
2. **翻页失效**：手工拼 API URL 翻页时，`pageNum=任意值` 都只返回第一页；只有点击"下一页"按钮才会触发真正的下一页请求。
3. **假 WAF 通过**：`waf_verify` 超时后仍 `return True`，导致后续静默失败。
4. **指纹随机化形同虚设**：`utils.py` 有整套随机化能力，但 `BrowserManager` 用的是写死的 UA/viewport，`randomize` 参数没传进去。
5. **无全局限速**：每个爬虫实例各自持有 `RateLimiter`，并发时整体 QPS 失控。

### 1.2 重构目标

| # | 目标 | 衡量标准 |
|---|------|---------|
| 1 | 消灭死锁 | 每线程独立浏览器，所有 Playwright 调用线程内自洽；无跨线程共享 |
| 2 | 翻页可靠 | 采用 Response 监听 + 点击"下一页"，由前端构造真实请求 |
| 3 | 三层解耦 | 浏览器管理层 / 调度层 / 操作层 职责清晰 |
| 4 | 反爬增强 | 指纹随机化 + 持久化会话 + 全局令牌桶限速 |
| 5 | 失败可控 | WAF "真失败"（截图 + 抛异常 + 有界重试），不再无限自愈 |

---

## 二、根因诊断

### 2.1 卡死的根因：Sync API 跨线程共享单例

Playwright **Sync API 不是线程安全的**：`sync_playwright()` 的驱动管道（greenlet）绑死在**创建它的线程**上。

当前 `BrowserManager` 是"全局单例 + 单一 `_context` + 多线程共享"：

- 第一个 worker 线程启动 playwright，管道绑在该线程；
- 其它 worker 线程调用 `_context.new_page()` / `page.evaluate()` 时，要在**别的线程的 greenlet** 上做阻塞派发 → 报错或**永久阻塞**；
- 触发 `_restart_browser()` 时，旧 playwright 从未 `__exit__`（留下僵尸进程），且重启在 worker 线程上进行，整段持有 `_browser_lock`；
- 一个线程卡在阻塞调用且握锁 → 其它线程全部在锁上等待 → **线程池整体冻结**。

**修复唯一正路**：每个线程拥有独立的 `sync_playwright` + browser，启动、使用、关闭全在同一线程内完成。

### 2.2 翻页失效的根因：自己拼 API URL 绕开了前端

`search-pc` 接口的"下一页"依赖前端 JS 构造的完整参数集（约 25 个，含 `scene`/`pageCode`/`source`/`requestId` 等）。当前 `WuyouApiParams` 只发 7 个参数，且 SPA 翻页不靠 URL 参数驱动 → 手拼 URL 永远拿第一页。

**修复**：不再自己拼 API 请求。改为 **`goto` 搜索页（HTML）让前端发第 1 页请求 + 点击"下一页"让前端发后续请求**，全程用 `page.on("response")` / `page.expect_response()` 被动捕获响应。

> 关于"为什么是监听而不是签名"：`search-pc` 大概率**不需要客户端加密签名**（参考 `scripts/crawler_example` 的 `ApiParams.to_dict()` 无 `sign` 字段也能跑通），它需要的是 ① WAF 放行 cookie ② 完整正确的参数集。监听方案让前端自动满足这两点，我们零成本搭便车。

---

## 三、核心设计决策

### 3.1 两类 URL 的区别（务必厘清）

| | 搜索页 URL（HTML） | API URL（数据接口） |
|---|---|---|
| 例子 | `we.51job.com/pc/search?keyword=Python&jobArea=010000` | `we.51job.com/api/job/search-pc?...（25 参数）` |
| 操作 | `goto` 它 | 监听它的响应（**不主动 fetch**） |
| 谁构造数据请求 | 前端 JS 读 URL 后自动补全并发出 | 我们只读响应，不构造 |

- **第 1 页 / 换城市换关键词**：`goto` 搜索页 HTML URL（只带 `keyword`/`jobArea`），前端补全其余参数并发 API 请求，监听捕获。
- **第 2 页起**：搜索页 URL 塞 `pageNum` 无效（SPA 不靠 URL 翻页），必须**点击"下一页"**触发前端发请求，监听捕获。

一句话：**`goto` 把请求构造交给前端；自己拼 API URL 是绕开前端（造不对）。监听方案的精髓是"永远让前端造请求"。**

### 3.2 浏览器并发模型

放弃"全局唯一浏览器"，改为 **每 worker 线程一个独立浏览器**。代价是并发时同时有 `workers` 个浏览器（内存换正确性，已确认可接受，不关注性能），收益是彻底消除跨线程死锁。

### 3.3 代理

`utils.py` 的代理相关代码（`load_proxies`/`random_proxy`/`PAID_PROXY_LIST`）**保留**，但调度层与浏览器层**一律不传 `proxy=`**。预留未来接入口，当前裸连。

---

## 四、三层架构总览

```
┌──────────────────────────────────────────────────────────────┐
│  Layer 2  调度层  CrawlScheduler                                │
│  ThreadPoolExecutor → 每个 worker 负责一个 (source, city)        │
│  职责：任务编排 / 自愈阈值 / 全局令牌桶限速 / 文件IO / 合并 / 进度    │
└───────────────┬──────────────────────────────┬───────────────┘
                │ 创建/持有(线程内)               │ 调用
                ▼                                ▼
┌──────────────────────────────┐   ┌──────────────────────────────┐
│ Layer 1 浏览器管理层           │   │ Layer 3 爬取操作层             │
│ BrowserSession                │   │ SiteFetcher                   │
│ 线程独立 playwright + browser  │←──│ WuyouFetcher / ZhipinFetcher  │
│ 持久化 context + 指纹 + 健康检查 │  │ goto过WAF + 监听 + 点击翻页 + 解析│
└──────────────────────────────┘   └──────────────────────────────┘
```

**铁律**：一个 `BrowserSession` 的"创建—使用—关闭"完整落在一个 worker 线程内。

---

## 五、Layer 1 · 浏览器管理层 `BrowserSession`

文件：`src/crawler/browser_session.py`（新增）

### 5.1 职责

- 提供**线程独立**的 Playwright 浏览器会话；
- 启动时应用**随机化指纹** + **持久化 context**（cookie 落盘复用）+ stealth；
- 提供 `page`、健康检查、有界重建、彻底关闭；
- **不**跨线程、**不**用全局单例、**不**传代理。

### 5.2 接口骨架

```python
class BrowserSession:
    """线程内独立的 Playwright 浏览器会话。
    所有方法必须在创建它的同一线程中调用。
    """

    def __init__(self, randomize: bool = True,
                 user_data_dir: str | None = None,
                 logger=None):
        self._pw = None
        self._context = None       # 持久化 context（本身就是 BrowserContext）
        self._page = None
        self.randomize = randomize
        self.user_data_dir = user_data_dir   # 每线程独立目录，避免 SingletonLock 冲突
        self.log = logger

    def start(self) -> None:
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()          # start()，不是 __enter__()
        args = build_fingerprint_args(self.randomize)  # 复用 utils 随机化，去掉 proxy
        self._context = self._pw.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            headless=True,                             # 或 channel/args 启用 --headless=new
            args=["--no-sandbox", "--disable-dev-shm-usage", "--headless=new"],
            **args,
        )
        try:
            from playwright_stealth import Stealth
            Stealth().apply_stealth_sync(self._context)
        except ImportError:
            pass
        self._page = self._context.new_page()

    @property
    def page(self):
        return self._page

    def is_healthy(self) -> bool:
        try:
            return self._context is not None and not self._page.is_closed()
        except Exception:
            return False

    def recreate(self) -> None:
        """同线程内重建（次数由调度层控制，避免无限重启）"""
        self.close()
        self.start()

    def close(self) -> None:
        for obj in (self._page, self._context):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        try:
            if self._pw:
                self._pw.stop()    # 与 start() 成对，杜绝僵尸进程
        except Exception:
            pass
        self._pw = self._context = self._page = None
```

### 5.3 指纹随机化工厂

在 `src/crawler/utils.py` 新增（复用现有随机函数，**剥离 proxy**）：

```python
def build_fingerprint_args(randomize: bool = True) -> dict:
    """返回 launch_persistent_context 的指纹参数（不含 proxy）"""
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
```

> 持久化会话：`user_data_dir` 建议放 `data/browser_profiles/{thread_name}`，每线程一个目录。多浏览器并存时目录不同即可避免 Chromium 的 `SingletonLock` 冲突。

---

## 六、Layer 2 · 爬取调度层 `CrawlScheduler`

文件：改造 `scripts/run_crawler.py`

### 6.1 职责

- 任务编排：城市分组、`--force`、自愈阈值 `should_re_crawl`；
- **全局令牌桶限速**（所有 worker 共享一个实例）；
- 线程池调度：每个 worker 负责一个 `(source, city)`，**在 worker 内创建/关闭 `BrowserSession`**；
- 文件 IO：写碎片 `data/raw/{source}/{city}/{keyword}.json` + 合并 `data/adapted/{source}_adapted.json`；
- rich 进度与日志。

### 6.2 全局令牌桶

新增 `src/crawler/utils.py`：

```python
class TokenBucket:
    """进程级线程安全令牌桶，所有 worker 共享一个实例"""

    def __init__(self, rate_per_sec: float, burst: int = 1):
        self._rate = rate_per_sec
        self._burst = burst
        self._tokens = float(burst)
        self._ts = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self._burst, self._tokens + (now - self._ts) * self._rate)
            self._ts = now
            if self._tokens < 1:
                wait = (1 - self._tokens) / self._rate
                time.sleep(wait)
                self._tokens = 0.0
            else:
                self._tokens -= 1
```

### 6.3 worker 主流程

```python
def crawl_city(source, city, keywords, pages, threshold,
               randomize, limiter, progress_cb):
    """整个函数运行在一个 worker 线程内"""
    log = logging.getLogger("crawler")
    profile_dir = os.path.join("data", "browser_profiles",
                               threading.current_thread().name)
    session = BrowserSession(randomize=randomize,
                             user_data_dir=profile_dir, logger=log)
    try:
        session.start()
        fetcher = make_fetcher(source, session, limiter, log)
        for kw in keywords:
            frag = keyword_fragment_path(source, city, kw)
            if not should_re_crawl(frag, pages, threshold, source, log):
                progress_cb(0); continue
            try:
                raw = fetcher.crawl(kw, city, pages)        # Layer 3
            except WafBlocked:
                log.error(f"❌ WAF | {source}/{city}/{kw} 被拦截，跳过")
                progress_cb(0); continue
            except Exception as e:
                log.error(f"❌ FAIL | {source}/{city}/{kw} → {e}")
                progress_cb(0); continue
            _adapt_dedup_save(raw, source, city, kw, log)   # 文件 IO
            progress_cb(len(raw))
    finally:
        session.close()    # worker 退出前务必关闭浏览器
```

---

## 七、Layer 3 · 爬取操作层 `SiteFetcher`

文件：`src/crawler/wuyou.py`（改造）、`src/crawler/zhipin.py`（同理）

### 7.1 职责

接收 Layer 1 的 `page`，完成：`goto` 过 WAF（真失败）→ 监听捕获第 1 页 → 点击"下一页"逐页捕获 → 解析 JSON → 去重返回。

### 7.2 监听 URL 的匹配规则（关键）

不能只看 URL，需叠加多重过滤，避免抓到同名的计数/聚合接口：

```python
def _is_search_api(resp) -> bool:
    return (
        "/api/job/search-pc" in resp.url
        and resp.request.method.upper() == "GET"
        and resp.status == 200
        and "json" in (resp.headers.get("content-type", "").lower())
    )
```

最终再由 `_parse_search_json` 校验 `resultbody.job.items` 是否为 list 兜底。

### 7.3 用 `expect_response` 替代"全局 handler + sleep"

旧写法（全局 `on("response")` + `wait_for_timeout`）有竞态，**改用 `expect_response` 把动作包起来**，确定性捕获且自带超时：

```python
def _capture(self, page, action, timeout_ms=15000) -> list[dict]:
    """执行 action（goto 或 click），确定性等待并捕获 search-pc 响应"""
    try:
        with page.expect_response(_is_search_api, timeout=timeout_ms) as info:
            action()
        resp = info.value
        return _parse_search_json(resp.text(), self.source)
    except PlaywrightTimeoutError:
        return []   # 由调用方判断是否停翻页 / WAF 失败
```

### 7.4 第 1 页：goto 搜索页过 WAF

```python
def crawl(self, keyword, city, max_pages) -> list[dict]:
    code = CITY_CODES.get(city, "")
    if not code:
        return []
    page = self.session.page
    search_url = f"{SEARCH_BASE}?{urlencode({'keyword': keyword, 'jobArea': code})}"

    # WAF 验证：goto 并等待 .joblist-item，真失败则抛异常 + 截图
    if not self._verify_waf(page, search_url, ".joblist-item", timeout=30):
        self._screenshot(page, "waf_fail", keyword, city)
        raise WafBlocked(f"{city}/{keyword}")

    all_jobs, seen = [], set()
    # 第 1 页：goto 已在 _verify_waf 内完成导航，这里直接抓首屏响应
    # （实现上把 goto 用 expect_response 包住，见 7.6 时序）
    ...
```

### 7.5 WAF "真失败" + 截图

```python
def _verify_waf(self, page, url, selector, timeout=30) -> bool:
    self.limiter.acquire()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
    except Exception as e:
        self.log.warning(f"  导航异常: {e}")
    for i in range(timeout):
        try:
            if page.evaluate(f"document.querySelectorAll('{selector}').length") >= 1:
                return True
        except Exception:
            pass
        if i > 0 and i % 5 == 0:
            self._screenshot(page, f"waf_wait_{i}s")   # 等待中也截图
        time.sleep(1)
    return False   # ← 真失败，不再 return True
```

> 截图统一调用 `BaseCrawler.save_screenshot` / 内部 `_screenshot`，输出 `data/logs/screenshots/`。WAF 等待中、超时、二次挑战时都截图。

### 7.6 第 2 页起：滚动 + 点击"下一页"

操作链要齐全，保证按钮可见可点：

```python
NEXT_SELECTORS = ["button.btn-next", "button:has-text('下一页')"]

def _goto_next_page(self, page) -> list[dict]:
    # 1. 滚到底，触发分页控件渲染
    page.mouse.wheel(0, 20000)
    page.wait_for_timeout(random.randint(400, 900))

    # 2. 定位按钮
    btn = None
    for sel in NEXT_SELECTORS:
        try:
            cand = page.wait_for_selector(sel, timeout=3000)
            if cand:
                btn = cand
                break
        except Exception:
            continue
    if not btn:
        return []                       # 找不到 → 停翻页

    # 3. 滚动入视口
    btn.scroll_into_view_if_needed()

    # 4. 判可点（最后一页会 disabled）
    if not btn.is_enabled():
        return []                       # 已到末页 → 停翻页

    # 5. 清遮挡（登录/扫码弹窗等），可选 dismiss

    # 6. 点击并捕获响应（拟人延迟）
    self.limiter.acquire()
    page.wait_for_timeout(random.randint(500, 1500))
    return self._capture(page, lambda: btn.click())
```

### 7.7 停翻页的完整条件（任一即停）

1. 找不到"下一页"按钮；
2. 按钮 `disabled`（末页）；
3. `expect_response` 超时（无响应）；
4. 本页 `items` 为空；
5. 本页 jobId 集合与上页**完全重复**（说明没真翻页）；
6. 达到 `max_pages`。

### 7.8 换城市/关键词

每个 `(keyword, city)` 重新 `goto` 搜索页（cookie 已热，WAF 基本秒过），第 1 页监听捕获，第 2 页起点击。**不靠 URL 参数翻页**。

---

## 八、横切关注点小结

| 能力 | 落点 | 做法 |
|------|------|------|
| 指纹随机化 | Layer 1 | `build_fingerprint_args()` 复用 utils（去 proxy）|
| 持久化会话 | Layer 1 | `launch_persistent_context(user_data_dir=每线程目录)` |
| 全局令牌桶限速 | Layer 2 建、Layer 3 调 | `TokenBucket` 单实例，所有 worker 共享，每次网络动作前 `acquire()` |
| WAF 真失败 | Layer 3 判、Layer 2 处置 | 超时 `return False` → 抛 `WafBlocked` + 截图 → 调度层跳过，有界重试 |
| 截图 | Layer 3 | WAF 等待/超时/二次挑战/找不到按钮时截图到 `data/logs/screenshots/` |
| 代理 | 全层 | 代码保留，**不启用** |
| headless 指纹 | Layer 1 | `--headless=new` + stealth |

---

## 九、文件改动清单

| 文件 | 改动 | 说明 |
|------|------|------|
| `src/crawler/browser_session.py` | 🟢 新增 | `BrowserSession`（每线程独立浏览器）|
| `src/crawler/base.py` | 🔴 重写 | 移除 `BrowserManager` 单例；`BaseCrawler` 保留 + 新增 `WafBlocked` 异常 |
| `src/crawler/utils.py` | 🟡 增量 | 新增 `build_fingerprint_args` / `TokenBucket`；代理函数保留不用 |
| `src/crawler/wuyou.py` | 🔴 改造 | `WuyouFetcher`：goto过WAF + 监听 + 点击翻页 |
| `src/crawler/zhipin.py` | 🟡 改造 | 同理（选择器/接口换 BOSS 的）|
| `scripts/run_crawler.py` | 🟡 改造 | worker 内建/关 `BrowserSession`；接入全局 `TokenBucket`；移除 proxy 传递 |

不改：`src/adapter/*`、`_parse_search_json` 解析逻辑、`CITY_CODES`。

---

## 十、实施步骤

1. **Step 1**：抽出 `BrowserSession`（Layer 1）+ `build_fingerprint_args`。
2. **Step 2**：定义 `WafBlocked` 异常；改造 `wuyou.py` 为 `WuyouFetcher`（监听 + goto + 点击翻页 + 真失败 + 截图）。
3. **Step 3**：调度层接入——`crawl_city` 内建/关 `BrowserSession`，用 `--workers 1` 串行验证**不再卡死、能翻页**。
4. **Step 4**：加入全局 `TokenBucket`，开并发（`--workers 3`）验证无死锁。
5. **Step 5**：`zhipin.py` 同理改造。
6. **Step 6**：跑通 `--merge-only` 验证碎片合并。

---

## 十一、验收标准

- [ ] `--workers 3` 连续运行不卡死、无 greenlet 报错；
- [ ] 单关键词能翻够 `max_pages` 页，且各页 jobId 不重复（证明真翻页）；
- [ ] WAF 失败时有截图、抛 `WafBlocked`、跳过该城市，进程继续；
- [ ] 日志显示每线程独立浏览器启动/关闭成对；
- [ ] 退出后无残留 chromium 僵尸进程；
- [ ] 全局 QPS 受令牌桶约束（与 `workers` 无关）。

---

## 十二、风险与对策

| 风险 | 可能性 | 影响 | 对策 |
|------|--------|------|------|
| "下一页"选择器变更 | 中 | 翻页停在第 1 页 | 多选择器兜底 + 找不到即停 + 截图留证 |
| 翻几页后 WAF 二次挑战 | 中 | 后续页失败 | 检测到即截图 + 抛 `WafBlocked`，有界重试 |
| 持久化 profile 目录被锁 | 低 | 浏览器启动失败 | 每线程独立 `user_data_dir`；启动失败清理重建 |
| `expect_response` 抓到非数据接口 | 低 | 解析为空 | 多重过滤 + `items` 兜底校验 |
| 多浏览器内存占用 | 中 | 资源升高 | 已确认不关注性能；必要时降 `workers` |
