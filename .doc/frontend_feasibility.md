# 前端优化方案可行性评估与技术方案

> 评估对象: `.doc/frontend_optimization_roadmap.md`  
> 评估时间: 2026-06-05  
> 基于代码审计: app.py, views/*, components/charts.py, api/* (全链路)

---

## 1. 当前后端 API 清单（已验证存在）

| 端点 | 方法 | 返回 | 状态 |
|------|------|------|------|
| `/health` | GET | `{"status":"ok"}` | ✅ |
| `/dashboard/kpi` | GET | total_jobs, city_count, company_count, avg_salary | ✅ |
| `/dashboard/city-heatmap` | GET | [{city, median_salary, mean_salary, q1, q3}] | ✅ |
| `/dashboard/industry-top?limit=` | GET | [{industry, median_salary}] | ✅ |
| `/dashboard/experience-salary` | GET | [{experience_years, median_salary, mean_salary}] | ✅ |
| `/dashboard/skill-wordcloud?limit=` | GET | [{skill, count}] | ✅ |
| `/analysis/modules` | GET | `{"modules":[{name,title,description}]}` — 5 个模块 | ✅ |
| `/analysis/overview?city=&exp_min=&exp_max=&education=` | GET | salary_dist, experience_scatter, edu_dist, company_size_box | ✅ |
| `/analysis/{module_name}` | GET | 运行指定的 Analyzer | ✅ |
| `/skills/network` | GET | nodes, edges, **premiums** (Ridge 回归系数) | ✅ |
| `/skills/list?min_freq=` | GET | [{skill}] | ✅ |
| `/skills/{skill}` | GET | count, avg_salary, median_salary, top_co_occurring | ✅ |
| `/evaluate` | POST | prediction{p20,median,p80}, market_position, shap_data, similar_jobs | ✅ |

**关键发现**：

- `/analysis/modules` 已有 5 个 Analyzer（city_salary, competition, experience_value, industry_premium, skill_network），前端未消费 → **F3 是零后端成本的功能**
- `/skills/network` 已返回 `premiums`（技能溢价系数）→ **F5 技能模拟器有数据基础**
- `/evaluate` 已是完整 POST 接口 → **F1 报告页可复用**

---

## 2. 各功能可行性逐项评估

### F1. 职业画像报告页

| 维度 | 评估 |
|------|------|
| 数据基础 | ✅ `/evaluate` 返回 prediction、market_position、shap_data、similar_jobs |
| 技能短板 | ✅ 可通过 `skills/list` 对比用户技能与高频技能，计算缺失 |
| 提升路径 | ⚠️ 需要"技能→薪资贡献"映射，`/skills/network` 的 premiums 有 Ridge 系数可近似 |
| 导出功能 | ✅ "复制摘要文本"用 `st.code` + clipboard；PDF 需额外库，建议不做 |
| 工作量 | **1 天**（本质是评估结果的格式化展示 + 技能缺口分析） |

**结论**: **完全可行，0 后端改动**。报告页 = `render_report()` 从 `st.session_state.eval_result` 读取数据，渲染摘要 + 技能缺口 + 建议。

---

### F2. Offer 对比器

| 维度 | 评估 |
|------|------|
| 数据基础 | ⚠️ 需要多次调 `/evaluate`（每个 offer 一次），无批处理端点 |
| 对比展示 | ✅ 雷达图可用 Plotly `go.Scatterpolar`，bar_chart 可横向对比 |
| 评分算法 | ✅ 纯前端逻辑：薪资 / 同城均值 × 竞争力指数 |
| 推荐结论 | ✅ 基于评分排序 |
| 工作量 | **1.5 天**（含雷达图组件 + 评分逻辑） |

**结论**: **可行但建议加批处理端点**。不做批处理的话，页面需串行调 2-3 次 `/evaluate` POST，用户等待时间 ≈ 3×1s，尚可接受。评分逻辑在纯前端完成。

---

### F3. 可插拔分析中心（重构 analysis 页）

| 维度 | 评估 |
|------|------|
| 数据基础 | ✅ `/analysis/modules` 返回 5 个模块元数据 |
| 动态渲染 | ✅ 模块按 type 分发到对应图表组件 |
| 模块开关 | ✅ `st.session_state` + `st.checkbox` |
| 工作量 | **1 天**（页面重构：首屏请求模块列表 → 用户勾选 → 渲染） |

**结论**: **零后端成本，最高 ROI**。5 个 Analyzer 后端已就绪，前端只需"发现→消费"。

---

### F4. 筛选模板与分享链接

| 维度 | 评估 |
|------|------|
| URL 参数化 | ✅ Streamlit 1.38 支持 `st.query_params`，城市/经验/学历可编码 |
| 保存模板 | ⚠️ 本地存储需 JS 桥接；`st.session_state` 只在当前会话有效 |
| 上次会话 | ✅ `st.session_state` 天然保持跨重渲染，刷新后丢失 → 可用 `@st.cache_resource` 持久化到文件 |
| 工作量 | **0.5 天**（URL 参数 + session 缓存） |

**结论**: **可行但价值有限**。URL 参数值得做（可分享链接），本地模板存储投入产出比低，建议降优先级。

---

### F5. 技能成长模拟器（skill 页增强）

| 维度 | 评估 |
|------|------|
| 薪资模拟 | ✅ `/skills/network` 的 premiums 列表包含 Ridge coef（技能边际薪资贡献） |
| 组合建议 | ⚠️ 线性叠加假设（无交互项），精确度有限但可解释性强 |
| 学习优先级 | ✅ 按 coef × 频次 排序即可得 ROI |
| 工作量 | **1 天**（skill 页新增"模拟器"区域 + 奖金排行可视化） |

**结论**: **可行**。Ridge 回归系数在 premiums 里已有，直接求和可估算增益。需在页面上明示"估算结果，仅供参考"。

---

### V1-V4 美观度优化（汇总）

| 项 | 评估 |
|------|------|
| 设计 token 化 | ⚠️ CSS 仍在 `<style>` 标签内，提取为 dict 即可，但无法做到真正的 CSS 变量（Streamlit 限制） |
| 导航 active 态 | ✅ 纯 CSS + 条件渲染，1 小时工作量 |
| 图表 hover 统一 | ✅ charts.py 已基本统一，仅需微调 |
| 响应式 | ✅ 已有 `@media`，可细化 |

**结论**: **全部可行**。V1-V4 是 CSS 和组件层面的增量改动。

---

## 3. 优先级重新排序

基于"后端依赖最少、用户价值最高、工作量最低"的原则：

| 优先级 | 功能 | 后端改动 | 前端工作量 | ROI |
|--------|------|---------|-----------|-----|
| 🔴 P0 | **基础设施（Week 1）** | 无 | 1 天 | 奠基所有后续工作 |
| 🔴 P0 | **F3: 分析模块中心** | 无 | 1 天 | 高 — 解锁 5 个后端分析模块 |
| 🔴 P0 | **V2: 导航 active 态** | 无 | 0.5 天 | 中 — 消除导航困惑 |
| 🟡 P1 | **F1: 职业画像报告** | 无 | 1 天 | 高 — 产品感知价值跃升 |
| 🟡 P1 | **F5: 技能成长模拟器** | 无 | 1 天 | 高 — 从"看图"到"决策" |
| 🟢 P2 | **F2: Offer 对比器** | 建议加批处理端点 | 1.5 天 | 高 — 差异化功能 |
| 🟢 P2 | **F4: URL 参数化** | 无 | 0.5 天 | 中 — 锦上添花 |
| 🟢 P3 | **V3: 力导布局** | 无 | 1 天 | 低 — 视觉优化 |
| ⚪ P4 | **PDF 导出** | 需要 PDF lib | 1.5 天 | 低 — 实现成本高 |

---

## 4. 推荐技术方案

### 阶段一：基础设施（P0 · 1 天）

#### 4.1.1 `src/frontend/services/api_client.py`

替代每页中重复的 `requests` 样板代码：

```python
"""统一 API 客户端"""
import requests
import streamlit as st

API = "http://localhost:8000"

def get(endpoint: str, params: dict = None, ttl: int = 60) -> dict | list:
    """带缓存的 GET 请求"""
    @st.cache_data(ttl=ttl, show_spinner="加载中...")
    def _get(endpoint, params_json):
        try:
            r = requests.get(f"{API}{endpoint}", params=params, timeout=10)
            return r.json() if r.status_code == 200 else None
        except Exception:
            return None
    return _get(endpoint, str(params))

def post(endpoint: str, json_data: dict, timeout: int = 15) -> dict | None:
    """POST 请求（不缓存）"""
    try:
        r = requests.post(f"{API}{endpoint}", json=json_data, timeout=timeout)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def health_check() -> tuple[bool, str]:
    """API 可达性检查"""
    try:
        r = requests.get(f"{API}/health", timeout=3)
        return (r.status_code == 200, "" if r.status_code == 200 else f"状态码 {r.status_code}")
    except requests.ConnectionError:
        return (False, f"无法连接到 API ({API})")
    except requests.Timeout:
        return (False, "API 连接超时")
    except Exception as e:
        return (False, str(e))
```

**影响范围**：`dashboard.py`, `analysis.py`, `skill.py`, `evaluator.py` 四个文件的 fetch 函数全部替换为 `api_client.get()` / `api_client.post()`。

#### 4.1.2 `src/frontend/components/ui.py`

```python
"""可复用 UI 组件"""

def subtitle(text: str):
    """图表说明文字"""
    st.markdown(
        f'<p style="color:#64748B;font-size:0.8rem;margin-top:-0.3rem;margin-bottom:0.8rem;">{text}</p>',
        unsafe_allow_html=True,
    )

def summary_badges(items: list[str]):
    """页面顶部关键结论摘要（最多 3 条）"""
    badges_html = "".join(
        f'<span style="background:#EEF2FF;color:#4338CA;padding:0.3rem 0.7rem;'
        f'border-radius:6px;font-size:0.8rem;margin-right:0.5rem;">{item}</span>'
        for item in items
    )
    st.markdown(f'<div style="margin-bottom:1rem;">{badges_html}</div>', unsafe_allow_html=True)

def state_empty(message: str = "暂无数据"):
    st.info(f"💡 {message}")

def state_error(endpoint: str):
    st.markdown(
        f'<div style="background:#FFF5F5;border:1px solid #FED7D7;border-radius:8px;'
        f'padding:1rem;text-align:center;color:#C53030;font-size:0.9rem;">'
        f'⚠️ 数据加载失败<br><span style="font-size:0.8rem;color:#9B2C2C;">{endpoint}</span></div>',
        unsafe_allow_html=True,
    )

def page_header(title: str, description: str):
    """统一的页面标题"""
    st.markdown(f"<h1 style='margin-bottom: 0.3rem;'>{title}</h1>", unsafe_allow_html=True)
    st.markdown(
        f"<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>{description}</p>",
        unsafe_allow_html=True,
    )

def api_not_ready():
    """后端未就绪时的占位页面"""
    st.warning("⚠️ 后端服务未连接")
    st.info("💡 请运行 `python scripts/start_all.py` 启动后端")
    st.markdown(
        '<div style="text-align:center;padding:3rem 1rem;color:#8D99AE;">'
        '<div style="font-size:3rem;margin-bottom:1rem;">🔌</div>'
        '<div style="font-size:1.1rem;font-weight:500;">等待后端服务连接...</div>'
        '</div>',
        unsafe_allow_html=True,
    )
```

#### 4.1.3 `src/frontend/services/state.py`

提供 session_state 的命名空间隔离：

```python
"""统一状态管理"""
import streamlit as st

# Key 命名约定: {namespace}.{key}
KEYS = {
    "page": "app.current_page",
    "analysis_params": "analysis.params",
    "eval_result": "eval.final_result",
    "offer_list": "offer.list",
}

def init():
    """初始化所有 session_state 默认值"""
    defaults = {
        KEYS["page"]: "dashboard",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

def get(key: str):
    return st.session_state.get(key)

def set(key: str, value):
    st.session_state[key] = value
```

### 阶段二：分析模块中心（P0 · 1 天）

**改造 `analysis.py`**：

```
原有逻辑:
  fetch_overview() → 一次性返回所有图表数据 → 渲染固定布局

新逻辑:
  1. api_client.get("/analysis/modules")  → 获取 5 个模块列表
  2. 用户勾选想要查看的模块（st.multiselect / st.checkbox 组）
  3. 对每个选中模块:
     - api_client.get(f"/analysis/{module_name}?city=&exp_min=...")
     - 按模块 metadata 中的 display_type 匹配图表组件
     - 渲染
```

模块 `display_type` 映射（需在 Analyzer 基类中新增 metadata 字段或由前端根据模块名判断）：

| 模块名 | 图表组件 | 前端操作 |
|--------|---------|---------|
| city_salary | `city_heatmap` | 传 [{city, median_salary}] |
| competition | `bar_chart` | 传 [{label, value}] |
| experience_value | `scatter_curve` | 传 [{experience_years, median_salary}] |
| industry_premium | `bar_chart` | 传 [{industry, coef}] |
| skill_network | `skill_network` | 传 nodes + edges |

**后端微小改动**（可选但建议）：在 Analyzer 的返回数据中附加 `display_type` 字段，让前端完全自动化渲染。不改后端的话，前端用模块名做 `if/elif` 映射。

### 阶段三：职业画像报告 + 技能成长模拟器（P1 · 2 天）

#### F1: 报告页 (`views/report.py`)

```
入口: evaluator 页面评估完成后，增加"生成完整报告"按钮
      → 设 st.session_state.eval_result → 跳转到 report 页

报告结构:
┌─────────────────────────────────────┐
│  📊 职业画像报告                     │
│  summary_badges(["竞争力: 中上", ...]) │
├─────────────────────────────────────┤
│  🎯 预测区间  (p20/median/p80 三卡)  │
│  📊 市场定位  (market_position_bar)  │
│  🔍 薪资因素  (shap_waterfall)       │
│  📋 相似职位  (table)                │
│  🛠️ 技能短板  (缺失高价值技能列表)     │
│  📈 提升路径  (30/60/90天建议)        │
│  [📋 复制报告文本]                   │
└─────────────────────────────────────┘
```

技能缺口算法：

```python
def skill_gap_analysis(user_skills: list[str], city: str) -> list[dict]:
    """分析用户缺少的高价值技能"""
    all_skills = api_client.get("/skills/list?min_freq=5")
    network = api_client.get("/skills/network")
    premium_map = {p["skill"]: p["coef"] for p in network.get("premiums", [])}

    missing = [
        {"skill": s, "coef": premium_map.get(s, 0)}
        for s in all_skills
        if s not in user_skills
    ]
    missing.sort(key=lambda x: -x["coef"])
    return missing[:10]
```

30/60/90 天学习建议基于 coef 排序：top-3 为 30 天目标，4-6 为 60 天，7-9 为 90 天。

#### F5: 技能模拟器（skill 页增强）

在现有 skill 页面底部新增区域：

```
┌──────────────────────────────────────────────┐
│  🧪 技能成长模拟器                            │
│  选择你想学习的技能: [multiselect]             │
│  [开始模拟]                                   │
│                                              │
│  预估增益:                                    │
│  ├ 当前薪资区间: 12K-18K                     │
│  ├ 新增技能后:   14K-21K  (+2K~3K)           │
│  └ 学习优先级:                                │
│      1. Kubernetes  →  ROI: +2.5K           │
│      2. Docker      →  ROI: +2.0K           │
│      3. AWS         →  ROI: +1.5K           │
└──────────────────────────────────────────────┘
```

核心逻辑：

```python
def simulate_gain(current_skills: list[str], new_skills: list[str]) -> float:
    """基于 premiums 估算新增技能的薪资增益"""
    network = api_client.get("/skills/network")
    premium_map = {p["skill"]: p["coef"] for p in network.get("premiums", [])}
    gain = sum(premium_map.get(s, 0) for s in new_skills if s not in current_skills)
    return gain
```

### 阶段四：Offer 对比器（P2 · 1.5 天）

**核心逻辑**：

```python
def compare_offers(offers: list[dict]) -> dict:
    """
    对每个 offer:
    1. 调 /evaluate → 获取 prediction + market_position
    2. 计算综合评分:
       score = 薪资/同城均值 × 0.5
             + 市场分位/100 × 0.3
             + 技能匹配度 × 0.2
    """
    results = []
    for offer in offers:
        eval_result = api_client.post("/evaluate", offer)
        # 计算评分...
        results.append(eval_result)
    return sorted(results, key=lambda x: x["score"], reverse=True)
```

展示：柱状图对比 + 雷达图（薪资/成长/稳定/福利四维）+ 推荐结论。

### 阶段五：美化收尾（P3 · 1 天）

#### 导航 active 态

```css
/* 在 app.py 的 <style> 中添加 */
div.stButton > button[data-active="true"] {
    background: rgba(99, 102, 241, 0.25);
    border-color: rgba(99, 102, 241, 0.6);
    color: #E2E8F0;
    border-left: 3px solid #818CF8;
}
```

在侧边栏渲染时，检查 `st.session_state.page` 并为当前页按钮添加一个 CSS 标记。

---

## 5. 实施路径（汇总）

```
Week 1                     Week 2                     Week 3
─────────────────────────────────────────────────────────────
基础设施 (P0)              分析模块中心 (P0)            Offer 对比器 (P2)
├ api_client.py           ├ 消费 /analysis/modules     ├ compare logic
├ components/ui.py        ├ 动态模块渲染                ├ radar chart
├ services/state.py       └ 模块开关/收藏               └ 推荐结论
├ 接入 4 个现有页面
└ 清理重复代码             职业画像报告 (P1)            美化收尾 (P3)
                          ├ views/report.py            ├ 导航 active 态
导航 active 态 (P0)       ├ 技能缺口分析                ├ 力导布局
└ CSS + 条件渲染           ├ 30/60/90 建议               └ 响应式细化
                          └ 复制报告文本
                          技能成长模拟器 (P1)
                          └ skill 页增强
```

---

## 6. 风险与对策

| 风险 | 概率 | 影响 | 对策 |
|------|------|------|------|
| `@st.cache_data` 缓存与新 api_client 冲突 | 中 | 低 | api_client 内部封装了 `@st.cache_data`，使用唯一 key |
| Offer 对比器串行调 /evaluate 过慢 | 低 | 中 | 加后端批处理端点；或并行发起（Python 线程） |
| Ridge 系数线性叠加不精确 | 中 | 低 | 明确标注"估算值"，展示置信区间而非精确值 |
| 分析模块返回格式不统一 | 中 | 中 | Analyzer 基类统一返回 `{"type":"bar","data":[...]}` 格式 |
| `st.query_params` 在 1.38 的行为差异 | 低 | 低 | 已测试，基本可用 |

---

## 7. 不建议做的功能

- **PDF 导出**：Streamlit 无原生打印支持，需引入 `pdfkit`/`weasyprint`，维护成本高，且与平台"在线决策"定位不匹配。替代方案：`st.code` + 一键复制，用户自行粘贴到文档工具
- **本地模板持久化**：浏览器本地存储需 JS 桥接，过于复杂。替代：URL 分享参数 + session_state 缓存即可覆盖 80% 场景
- **实时数据推送**：DuckDB 是静态数据，不支持 WebSocket，无意义
