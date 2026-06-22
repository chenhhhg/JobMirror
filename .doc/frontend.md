# 职镜前端架构文档

> 最后更新: 2026-06-05 | 框架: Streamlit 1.38.0 | Python 3.9

---

## 一、项目结构

```
src/frontend/
├── app.py                      # 主入口：全局 CSS、侧边栏、页面路由
├── components/
│   └── charts.py               # Plotly 图表封装组件（全部 10 种图表类型）
└── views/                      # 页面模块（注意：目录名不能为 pages）
    ├── dashboard.py            # 数据驾驶舱
    ├── analysis.py             # 多维分析
    ├── skill.py                # 技能需求网络
    └── evaluator.py            # 薪资评估器

scripts/
└── start_all.py                # 一键启动后端 + 前端，日志输出到 data/logs/
```

## 二、架构概览

```
┌──────────────────────────────────────────────────┐
│                   Streamlit App                   │
│  ┌────────────┐  ┌────────────────────────────┐  │
│  │  sidebar   │  │       main content          │  │
│  │            │  │  ┌──────────────────────┐   │  │
│  │  brand     │  │  │  dashboard / analysis │   │  │
│  │  nav btn   │  │  │  skill / evaluator    │   │  │
│  │            │  │  └──────────────────────┘   │  │
│  │  footer    │  │                              │  │
│  └────────────┘  └────────────────────────────┘  │
│                        │                          │
│             ┌──────────┴──────────┐               │
│             │  components/charts  │               │
│             │  (Plotly widgets)   │               │
│             └─────────────────────┘               │
└──────────────────────────────────────────────────┘
         │  HTTP  (localhost:8000)
         ▼
┌─────────────────┐
│  FastAPI Backend │
└─────────────────┘
```

- **单页应用 (SPA)**：通过 `st.session_state.page` 实现客户端路由，非多页面模式
- **数据流**：`API (DuckDB) → 拉取 JSON → st.cache_data 缓存 → Plotly 渲染`
- **样式**：所有 CSS 内联在 `app.py` 的 `<style>` 标签中，无外部 CSS 文件
- **图表**：全部使用 Plotly（`plotly.graph_objects`），不使用 `pyplot` 或 Vega-Lite

## 三、页面路由机制

**关键设计决策**：不使用 Streamlit 的 `pages/` 多页面机制，改为手动 SPA 路由。

```python
# 路由通过 st.button 点击事件切换 session_state
if st.button("📊  驾驶舱", key="nav_dashboard", use_container_width=True):
    st.session_state.page = "dashboard"

# 渲染对应页面
if st.session_state.page == "dashboard":
    render_dashboard()
elif st.session_state.page == "analysis":
    render_analysis()
# ...
```

**为什么用 `views/` 而不是 `pages/`？**

Streamlit 会自动识别 `app.py` 同级目录下名为 `pages/` 的子目录，将其中所有 `.py` 文件渲染为侧边栏导航标签页。这些自动生成的标签页会：

1. 与我们自定义的侧边栏导航按钮并存，造成混乱
2. 点击后跳转到 Streamlit 自动渲染的页面，右侧内容变空（因为路由逻辑失效）

**解决方案**：将页面目录重命名为 `views/`，Streamlit 不再自动识别，只保留我们的自定义导航。

## 四、全局 CSS 设计系统

### 配色

| Token | 值 | 用途 |
|-------|-----|------|
| 主色 | `#6366F1` | 指标卡数值、按钮渐变 |
| 主色 hover | `#4F46E5` | 按钮 hover |
| 侧边栏背景 | `#0F172A` → `#1E293B` | 渐变 |
| 页面背景 | `#F4F5F9` | 全局背景 |
| 文字主色 | `#1A1A2E` | 标题 |
| 文字辅助 | `#475569` / `#64748B` / `#94A3B8` | 三级灰度（浓→淡） |
| 卡片边框 | `rgba(0,0,0,0.03)` | 微边框 |

### CSS 类

| 类名 | 用途 |
|------|------|
| `.metric-card` | KPI 指标卡：白底、顶部 3px 色条、居中文本 |
| `.card` | 通用内容卡片：白底、14px 圆角、hover 阴影 |
| `.filter-panel` | 筛选面板 |
| `.brand` | 侧边栏品牌标识区（渐变文字） |
| `button[kind="primary"]` | 主按钮：渐变紫色 + hover 发光 |

### 字体

```css
font-family: 'Inter', 'Noto Sans SC', -apple-system, sans-serif;
```

优先使用 Inter（英文/数字），中文字体回退到 Noto Sans SC，再回退系统字体。

## 五、图表组件（charts.py）

所有图表统一使用 Plotly `graph_objects`，全局主题常量：

```python
THEME_LAYOUT = dict(
    font={"family": "..."},
    paper_bgcolor="#FFFFFF",
    plot_bgcolor="#FFFFFF",
    margin=dict(l=40, r=20, t=30, b=40),
    hovermode="closest",
)
```

### 组件清单

| 函数 | 类型 | 数据要求 | 使用页面 |
|------|------|---------|---------|
| `kpi_card()` | Indicator | `title, value, delta` | （备用） |
| `city_heatmap()` | Bar (horizontal) | `city, median_salary, mean_salary, q1, q3` | dashboard |
| `bar_chart()` | Bar (vertical) | 通用 `x_field, y_field` | dashboard, analysis, skill |
| `scatter_curve()` | Scatter + Line | `x_field, y_field, fitted_field(optional)` | dashboard, analysis |
| `pie_chart()` | Pie (donut) | `label_field, value_field` | analysis |
| `box_plot()` | Box (pre-aggregated) | `group_field, min, q1, median, q3, max` | analysis |
| `skill_wordcloud()` | Scatter (text) | `skill, count` | dashboard |
| `skill_network()` | Scatter (node+edge) | `nodes[].name/size/avg_salary, edges[].source/target` | skill |
| `shap_waterfall()` | Bar (stacked) | `base_value, features[].name/contribution` | evaluator |
| `market_position_bar()` | Gauge | `percentile, median_salary, city_avg` | evaluator |

### 注意事项

- `skill_network()` 中 `hovermode` **不要重复传入**，`THEME_LAYOUT` 已包含 `hovermode="closest"`。重复会导致 `TypeError: got multiple values for keyword argument 'hovermode'`
- `bar_chart()` 的 `color` 参数接受单个颜色字符串，非列表
- 词云图通过 `mode="text"` 的散点图模拟，text 的大小和颜色分别编码频次

## 六、数据缓存策略

所有页面使用 `@st.cache_data` 缓存 API 响应：

| 页面 | 函数 | TTL | 说明 |
|------|------|-----|------|
| dashboard | `fetch()` | 60s | 通用数据拉取，show_spinner |
| dashboard | `fetch_kpi()` | 60s | KPI 独立缓存 |
| analysis | `fetch_cities()` | 300s | 城市列表 |
| analysis | `fetch_overview()` | 300s | 筛选后的分析数据 |
| skill | `fetch_network()` | 300s | 技能网络 |
| skill | `fetch_skill_detail()` | 300s | 技能详情 |
| evaluator | `fetch_cities()` | 300s | 城市列表 |
| evaluator | `fetch_skills()` | 300s | 技能列表 |

TTL 选择原则：dashboard 数据变化快用 60s，分析/技能页面数据稳定用 300s。

## 七、错误处理与日志

### 前端异常日志

`app.py` 在 Streamlit 导入前注册了全局 `sys.excepthook`，所有未捕获异常写入：

```
data/logs/frontend_errors.log
```

格式：时间戳 + 完整 traceback。

### API 降级

每个页面独立处理 API 不可用：

- `dashboard`: 启动时调 `/health` 检查，失败显示等待连接界面
- `analysis`: 数据为 0 时显示"请调整筛选条件"
- `skill`: 网络/节点为空时显示提示
- `evaluator`: POST 错误显示具体错误信息

### start_all.py 日志

`scripts/start_all.py` 会为每个子进程创建独立日志文件：

```
data/logs/api_20260605_HHMMSS.log
data/logs/frontend_20260605_HHMMSS.log
```

stdout 和 stderr 合并输出。

## 八、各页面 API 依赖

### Dashboard

| 端点 | 方法 | 用途 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/dashboard/kpi` | GET | KPI 卡片 |
| `/dashboard/city-heatmap` | GET | 城市热力图 |
| `/dashboard/industry-top?limit=8` | GET | 行业排行 |
| `/dashboard/experience-salary` | GET | 经验曲线 |
| `/dashboard/skill-wordcloud?limit=50` | GET | 技能词云 |

### Analysis

| 端点 | 方法 | 用途 |
|------|------|------|
| `/dashboard/city-heatmap` | GET | 获取城市列表 |
| `/analysis/overview?city=&exp_min=&exp_max=&education=` | GET | 筛选+分析数据 |

### Skill

| 端点 | 方法 | 用途 |
|------|------|------|
| `/skills/network` | GET | 技能网络节点/边 |
| `/skills/{skill}` | GET | 单个技能详情 |
| `/skills/list?min_freq=5` | GET | 技能列表（evaluator 共用） |

### Evaluator

| 端点 | 方法 | 用途 |
|------|------|------|
| `/skills/list?min_freq=5` | GET | 技能列表 |
| `/dashboard/city-heatmap` | GET | 城市列表 |
| `/evaluate` | POST | 薪资评估（JSON body） |

## 九、版本兼容性注意事项

### Streamlit 1.38.0 限制

| 不可用 | 替代方案 |
|--------|---------|
| `st.button(width='stretch')` | `st.button(use_container_width=True)` |
| `st.multiselect` 默认值必须在 options 中 | 提前过滤：`[s for s in defaults if s in skills]` |
| `pages/` 目录自动多页面 | 改用 `views/` 目录 |

### Plotly 注意事项

- `fig.update_layout()` 中参数不要与 `**THEME_LAYOUT` 中的 key 重复
- 词云图的文字颜色使用 `textfont.color`（list[str]），非 `marker.color`
- `Bar` trace 的 `orientation='h'` 对应水平柱状图

### 环境变量

必须在 Streamlit 导入 **之前** 设置：

```python
os.environ["STREAMLIT_TELEMETRY_DISABLED"] = "true"
os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
```

否则 Streamlit 会向 `api.segment.io/v1/t` 发送遥测请求，网络不通时阻塞渲染。

## 十、样式微调指南

### 调色板快速参考

```
文字层级：slate-900 (#1A1A2E) → slate-600 (#475569) → slate-500 (#64748B) → slate-400 (#94A3B8)
主色系列：indigo-500 (#6366F1) → indigo-600 (#4F46E5) → indigo-700 (#4338CA)
侧边栏：slate-900 (#0F172A) → slate-800 (#1E293B)
```

### 卡片说明文字

使用统一的 `_subtitle()` 函数（位于 `dashboard.py`），样式：

```html
<p style="color:#64748B;font-size:0.8rem;margin-top:-0.3rem;margin-bottom:0.8rem;">说明文字</p>
```

### 指标卡说明

在 `metric-card` 内部底部添加：

```html
<div style="font-size:0.7rem;color:#94A3B8;margin-top:0.15rem;">描述</div>
```


## 十一、前端测试方案

### 测试分层架构

前端代码按测试依赖拆分为 3 层：

```
+------------------------------------------------------------------+
|  层1: 数据获取层 (views/ 中的 fetch_* 函数)                        |
|  逻辑: HTTP 请求 → 缓存 → 返回 list/dict                           |
|  测试: 用 requests-mock 模拟后端                                  |
+------------------------------------------------------------------+
|  层2: 图表渲染层 (components/charts.py)                           |
|  逻辑: JSON data → Plotly Figure                                  |
|  测试: 纯函数，给 mock 数据验证 figure 属性                        |
+------------------------------------------------------------------+
|  层3: Streamlit 页面集成 (views/*.py 的 render_* 函数)             |
|  逻辑: 布局 + 组件编排 + 缓存                                     |
|  测试: streamlit.testing.AppTest 无头运行（可选，ROI 低）          |
+------------------------------------------------------------------+
```

### 依赖

| 框架 | 用途 | 安装 |
|------|------|------|
| pytest 8.3.0 | 测试框架 | ✅ requirements.txt 已有 |
| requests-mock 1.12.1 | Mock HTTP 请求 | `pip install requests-mock` |
| streamlit.testing.AppTest | Streamlit 无头测试 | ✅ Streamlit 1.38 内置 |

### 测试文件结构

```
tests/
├── conftest.py                     # 全局 fixture（mock_jobs, temp_parquet）
├── test_frontend/                  # 前端专用测试目录
│   ├── __init__.py
│   ├── conftest.py                 # 前端 fixture（mock_health_ok）
│   ├── test_charts.py              # P0: 图表组件（42 个测试）
│   └── test_fetchers.py            # P1: 数据获取（13 个测试）
├── test_api.py                     # API 层（已有）
├── test_cleaning.py                # 清洗层（已有）
└── ...
tools/
└── test_report.py                  # 一键测试报告脚本
```

### P0: 图表组件测试 (test_charts.py)

**覆盖范围**：10 种图表类型 + 2 个主题辅助函数，共 42 个测试。

| 测试类 | 测试数 | 验证重点 |
|--------|--------|---------|
| `TestBarChart` | 7 | 基本数据、空数据、limit 截断、标题、自定义/默认颜色、文本标签 |
| `TestCityHeatmap` | 4 | 水平方向、空数据、colorscale、hover customdata |
| `TestPieChart` | 3 | donut hole、空数据、 labels/values |
| `TestScatterCurve` | 5 | 散点+线、拟合曲线、空数据、customdata、图例文字 |
| `TestSkillWordcloud` | 5 | text mode、空数据、尺寸归一化、limit、hover |
| `TestSkillNetwork` | 2 | 空节点、节点+边共 2 个 trace |
| `TestMarketPositionBar` | 3 | indicator type、百分位值、阈值 |
| `TestShapWaterfall` | 4 | 基础瀑布、空 features、max_features 截断、正负颜色 |
| `TestBoxPlot` | 3 | 预聚合 box、空数据、多 group |
| `TestThemeHelpers` | 6 | grid/zeroline、paper_bg、hovermode、THEME_LAYOUT 完整性、COLORS |

**编写模式**：

```python
def test_basic_bar(self):
    data = [{"city": "北京", "median_salary": 15.0}]
    fig = bar_chart(data, x_field="city", y_field="median_salary")
    assert isinstance(fig, go.Figure)
    assert fig.data[0].type == "bar"
    assert list(fig.data[0].x) == ["北京"]
```

### P1: 数据获取层测试 (test_fetchers.py)

**覆盖范围**：3 个函数 × 所有错误路径，共 13 个测试。

| 测试类 | 测试数 | 验证重点 |
|--------|--------|---------|
| `TestFetch` | 5 | 成功、500、ConnectionError、Timeout、dict 自动包装 |
| `TestCheckApi` | 4 | 健康、503、ConnectionError、Timeout |
| `TestFetchKpi` | 3 | 成功、ConnectionError、500（注意：setup_method 清除缓存） |

**缓存隔离策略**：

```python
# fetch() 使用唯一 endpoint 避免 @st.cache_data 串扰
def _unique_endpoint():
    global _COUNTER; _COUNTER += 1
    return f"/test_{_COUNTER}"

# fetch_kpi() 无参，使用 setup_method 清除缓存
class TestFetchKpi:
    def setup_method(self):
        st.cache_data.clear()
```

### 运行方式

```bash
# 仅运行前端测试（55 个）
python -m pytest tests/test_frontend/ -v --tb=short

# 运行全部测试（341 个）
python -m pytest tests/ -q --tb=short

# 带覆盖率（需 pytest-cov）
python -m pytest tests/test_frontend/ --cov=src/frontend

# 一键测试报告
python tools/test_report.py
```

### 已知的版本兼容性问题

| 问题 | 表现 | 解决方案 |
|------|------|---------|
| `@st.cache_data` 跨测试缓存 | 后续测试拿到缓存结果而非 mock | `_unique_endpoint()` 或 `setup_method` 清缓存 |
| `fig.update_layout(**THEME_LAYOUT, margin=...)` | `TypeError: got multiple values for keyword` | `**{k:v for k,v in THEME_LAYOUT.items() if k != "margin"}` |
| `requests_mock.exceptions` 不存在某些类型 | `AttributeError` | 改用 `requests.exceptions.Timeout` / `ConnectionError` |
