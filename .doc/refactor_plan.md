# 爬虫架构重构计划 — 告别 WAF 拦截

> 日期：2026-06-04
> 触发原因：现架构每次爬取都新建浏览器 + 导航页面，反复触发 WAF，导致被反爬拦截

---

## 一、问题诊断

### 1.1 现有架构（反爬高危）

```
crawl("Python", "北京") ──→ sync_playwright() ──→ browser.new_context()
                                                      │
                                                      ↓
                                                 page.goto(url)
                                                      │
                                                      ↓  ← WAF 验证
                                                 on_response 监听 API
                                                      │
                                                      ↓
                                                 ← ← → page.goto(翻页)
                                                        │
                                                        ↓  ← 再次触发 WAF
                                                   下一页监听

crawl("Java", "北京") ──→ sync_playwright() ──→ browser.new_context()
                                                      │
                                                      ↓  ← 重新触发 WAF！
                                                 page.goto(url)
```

**问题链：**
1. 每个 `crawl()` 调用启动新浏览器 → 建立新 TCP 连接
2. 每次 `page.goto()` 导航搜索页 → WAF 检测新会话 → 人脸/滑块验证
3. 15 城市 × 10 关键词 × 5 页 = 750 次导航 → 750 次 WAF 挑战
4. `on_response` 是被动监听 → 如果 API 被 WAF 拦截，什么也捕获不到（静默失败）
5. 无 WAF 等待逻辑 → 不等页面渲染完就开始翻页

### 1.2 Example 架构（反爬友好）

```
ensure_browser() ──→ 全局单例浏览器（复用进程）

                      ↓（只做 1 次）
                 page.goto(search_url) ──→ 等 .joblist-item 出现（最长 30s）
                                               │
                                               ├─ WAF 通过 ✓ → 记下 cookies
                                               └─ 超时无元素 → 换代理重试

                      ↓（N 次，零导航）
                 page.evaluate("fetch(api_url, {credentials:'include'})")
                      │
                      ↓  ← 在浏览器 JS 上下文执行，自动带已通过 WAF 的会话
                 JSON 反序列化
```

**优势：**
1. 整个爬虫生命周期**只导航 1 次** → 只触发 1 次 WAF
2. 后续所有请求通过 `page.evaluate(fetch(...))` → 复用已通过的会话
3. `credentials: 'include'` → 自动带 cookies、对齐请求头
4. WAF 通过后有显式检测（`.joblist-item` 元素出现），不等硬等
5. 支持 `playwright-stealth` 补全 30+ 指纹特征

---

## 二、重构目标

| # | 目标 | 衡量标准 |
|---|------|---------|
| 1 | 浏览器全局复用 | 整个爬虫进程只启动 1 次浏览器（非每关键词/城市） |
| 2 | API 调用全部改为 JS fetch | 零 `page.goto()` 翻页，翻页用 `fetch(params)` 替代 |
| 3 | 显式 WAF 验证 | 导航后主动检测页面元素，等待最长 30s |
| 4 | 失败自动切换 | WAF 验证失败 → 关闭浏览器 → 换代理 → 重试 |
| 5 | Python HTTP 降级（可选） | 如果浏览器耗尽，fallback 到 `requests` + cookies |

---

## 三、改动范围

### 文件清单

| 文件 | 改动等级 | 说明 |
|------|---------|------|
| `src/crawler/base.py` | 🔴 重写 | 全局浏览器单例 + WAF 验证 + JS fetch 工厂方法 |
| `src/crawler/wuyou.py` | 🔴 大幅改造 | 移除导航翻页，改为 JS fetch 翻页 |
| `src/crawler/zhipin.py` | 🟡 中等改造 | BOSS 同理，走 page.evaluate |
| `scripts/run_crawler.py` | 🟢 小幅调整 | 传递浏览器共享标记 |

### 不改动的文件

`utils.py`、`src/crawler/__init__.py`、`src/crawler/base.py` 中已有的 `save_screenshot` 等工具方法。

---

## 四、详细方案

### 4.1 `base.py` — 浏览器管理器

新增全局管理器 `BrowserManager`，替换当前的 `__init__` 中直接启动的方式。

```python
class BrowserManager:
    """全局 Playwright 浏览器管理器（单例）"""

    _instance = None
    _playwright = None
    _browser = None
    _context = None
    _page = None
    _waf_passed = False

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def ensure_browser(self, proxy: str = None) -> tuple:
        """启动或复用浏览器。返回 (browser, context, page)。"""
        ...

    def waf_verify(self, page, search_url: str, timeout: int = 30) -> bool:
        """导航搜索页 → 等待 WAF 通过 → 返回 cookies。
        
        通过检测 '.joblist-item' 或 '.job-card' 判断。
        失败时关闭浏览器，返回 False。
        """
        ...

    def js_fetch(self, page, url: str, params: dict = None) -> dict:
        """在浏览器 JS 上下文中执行 fetch 请求。
        
        返回反序列化的 JSON dict，或 {'error': '...'}。
        """
        ...

    def close(self):
        """关闭浏览器，清理状态。"""
        ...
```

同时 `BaseCrawler` 中新增实例方法：

```python
class BaseCrawler(ABC):
    def get_page(self):
        """返回 BrowserManager 共享的 page 对象"""
        return BrowserManager.get_instance().ensure_browser(proxy=self.proxy)
```

### 4.2 `wuyou.py` — JS fetch 翻页

**核心变化：** `crawl()` 不再循环调用 `fetch_list()`（每次都新建浏览器），改为在 `crawl()` 内一次性管理浏览器生命周期，逐页 JS fetch。

```python
def crawl(self, keyword: str, city: str, max_pages: int = 5) -> List[dict]:
    # 第 1 步：获取/创建共享浏览器
    browser, ctx, page = BrowserManager.get_instance().ensure_browser(self.proxy)

    # 第 2 步：首次导航过 WAF（全局只做 1 次）
    if not BrowserManager.get_instance().waf_passed:
        search_url = self._build_search_url(keyword, city_code)
        ok = BrowserManager.get_instance().waf_verify(page, search_url)
        if not ok:
            return []

    # 第 3 步：逐页 JS fetch（零导航）
    for pg in range(1, max_pages + 1):
        params = {
            'api_key': '51job',
            'keyword': keyword,
            'jobArea': city_code,
            'pageNum': pg,
            'pageSize': 20,
            # ... 仿 config.py 的 ApiParams
        }
        data = BrowserManager.get_instance().js_fetch(page, API_URL, params)
        if data.get('error'):
            break
        jobs = parse_search_json(data)
        ...
```

#### 现有 `fetch_list()` 可简化为调 JS fetch 的辅助方法或被移除。

### 4.3 `zhipin.py` — 同理改造

BOSS 同样需要改成 JS fetch：
- 首次导航到 BOSS 搜索页过 WAF
- 检测 `.job-list` 或 `.search-job-result` 元素出现
- 后续页用 `page.evaluate("fetch(url, {credentials:'include'})")`

### 4.4 站点专用 API 参数配置

每个爬虫新增 API 参数 dataclass（参考 `config.py` 的 `ApiParams`）：

```python
# wuyou.py 内部
@dataclass
class WuyouApiParams:
    api_key: str = "51job"
    keyword: str = ""
    jobArea: str = ""
    pageNum: int = 1
    pageSize: int = 20
    # ...

    def to_dict(self) -> dict:
        import time
        import random
        return {
            'api_key': self.api_key,
            'timestamp': str(int(time.time() * 1000)),
            'keyword': self.keyword,
            'jobArea': self.jobArea,
            'pageNum': str(self.pageNum),
            'pageSize': str(self.pageSize),
            # 每页加随机参数扰动
            '_t': str(random.randint(100000, 999999)),
            # ...
        }
```

### 4.5 降级策略

当浏览器 JS fetch 连续失败 N 次，记录截图后：

```python
# 降级 1：换城市/关键词重试（不重启浏览器）
if consecutive_failures >= 3:
    log.warning("JS fetch 连续失败，尝试重新导航过 WAF")
    BrowserManager.get_instance().close()
    page = BrowserManager.get_instance().ensure_browser(new_proxy)
    # 重试当前城市

# 降级 2：如果所有代理都试过，终止并生成报告
if all_proxies_exhausted:
    log.error("所有代理均被拦截，生成爬取报告")
    browser_report.save()
    return partial_results
```

---

## 五、实施步骤

### Step 1: `BrowserManager` 类（base.py，预计 2h）

```python
class BrowserManager:
    """全局单例，管理 Playwright 浏览器生命周期 + WAF 验证 + JS fetch"""

    _instance = None
    _playwright = None
    _browser = None
    _context = None
    _page = None
    _proxy_url = None
    waf_passed = False
    city_for_waf = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def ensure_browser(self, proxy_url: str = None):
        """启动浏览器（首次）或复用已有浏览器"""
        ...

    def waf_verify(self, url: str, timeout: int = 30) -> bool:
        """导航到搜索页，等待 WAF 通过

        检测逻辑：
        1. page.goto(url, wait_until='domcontentloaded')
        2. for i in range(timeout):
             cnt = page.evaluate(
               "document.querySelectorAll('.joblist-item').length"
             )
             if cnt >= 1: return True
             time.sleep(1)
        3. return False  # 超时
        """
        if self.waf_passed:
            return True  # 已通过，跳过
        ...

    def js_fetch(self, url: str, params: dict = None) -> dict:
        """在浏览器上下文执行 fetch"""
        js = """
        async (params) => {
            const url = '...' + new URLSearchParams(params).toString();
            const res = await fetch(url, { credentials: 'include' });
            if (!res.ok) return {error: 'HTTP ' + res.status};
            const text = await res.text();
            if (text.startsWith('<') || text.length < 100)
                return {error: 'WAF拦截'};
            return JSON.parse(text);
        }
        """
        return self._page.evaluate(js, params)

    def close(self):
        """关闭浏览器，重置状态"""
        ...
```

### Step 2: `wuyou.py` 改用 JS fetch（预计 3h）

- 定义 `WuyouApiParams` dataclass
- 重写 `crawl()`：浏览器生命周期管理 → JS fetch 翻页
- 保留 `fetch_list()` 作为单页封装的辅助方法

### Step 3: `zhipin.py` 同理改造（预计 2h）

### Step 4: 集成 `playwright-stealth`（预计 0.5h）

```bash
pip install playwright-stealth
```

在 `ensure_browser()` 的 `context` 创建后调用：

```python
from playwright_stealth import Stealth
Stealth().apply_stealth_sync(self._context)
```

### Step 5: 验证与测试（预计 1h）

- 确认只导航 1 次浏览器
- 通过日志确认 JS fetch 成功返回数据
- 运行 `--merge-only` 验证碎片合并

---

## 六、风险与备选方案

| 风险 | 可能性 | 影响 | 备选方案 |
|------|--------|------|---------|
| BOSS 直聘的 JS fetch 也有 WAF | 高 | BOSS 数据获取失败 | BOSS 走 requests + cookies iframe 方案 |
| 浏览器内存泄漏（长时间运行） | 中 | 进程崩溃 | 每 1000 次 fetch 轮换页面 |
| `playwright-stealth` 与 Playwright 版本不兼容 | 低 | 无法应用 stealth | 手动打 webdriver 补丁 |
| 单例并发竞争（ThreadPoolExecutor） | 中 | 多个线程争用 page | 加线程锁或每个线程独立 page |

---

## 七、预期效果

| 指标 | 优化前 | 优化后 |
|------|--------|--------|
| 每次爬取浏览器启动次数 | 15 城市 × 10 关键词 = **150 次** | **1 次**（全局复用） |
| WAF 触发次数 | 每次 `page.goto()` 都触发 = 750+ 次 | **1 次**（首次导航） |
| 单城市爬取时间（5 页） | ~30s（含浏览器启动 + 导航） | ~5s（纯 JS fetch） |
| WAF 拦截概率 | 极高（几十次挑战必封） | 极低（只挑战 1 次） |
