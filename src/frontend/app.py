"""职镜 - Streamlit 主入口"""

# ── 必须在任何 Streamlit 导入前禁用遥测 ──
import os
os.environ["STREAMLIT_TELEMETRY_DISABLED"] = "true"
os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

# ── 全局异常捕获，写入日志文件 ──
import sys
import traceback
from datetime import datetime

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "logs")
os.makedirs(LOG_DIR, exist_ok=True)

_error_log_path = os.path.join(LOG_DIR, "frontend_errors.log")

def _log_exception(exc_type, exc_value, exc_tb):
    """将未捕获的异常写入日志文件"""
    with open(_error_log_path, "a", encoding="utf-8") as f:
        f.write(f"\n=== {datetime.now().isoformat()} ===\n")
        traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
        f.write("\n")
    # 仍然打印到 stderr
    sys.__excepthook__(exc_type, exc_value, exc_tb)

sys.excepthook = _log_exception

import streamlit as st


# ── 页面配置 ───────────────────
st.set_page_config(
    page_title="职镜 - 薪资分析平台",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS 全局样式 ───────────────────
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+SC:wght@400;500;600;700&display=swap');

    * { font-family: 'Inter', 'Noto Sans SC', -apple-system, sans-serif; }

    .main > div { padding: 0 2rem; }

    h1, h2, h3 { color: #1A1A2E; font-weight: 600; letter-spacing: -0.01em; }
    h1 { font-size: 1.75rem; }
    h2 { font-size: 1.35rem; }
    h3 { font-size: 1.1rem; }

    .stApp {
        background: #F4F5F9;
    }

    /* 消除 Streamlit 默认内边距 */
    .block-container { padding-top: 1.5rem !important; padding-bottom: 2rem !important; }

    /* ── 侧边栏 ── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0F172A 0%, #1E293B 100%);
    }
    section[data-testid="stSidebar"] .stMarkdown { color: #CBD5E1; }
    section[data-testid="stSidebar"] label { color: #94A3B8 !important; font-size: 0.8rem; }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div {
        background: rgba(255,255,255,0.08);
        border: 1px solid rgba(255,255,255,0.12);
        color: #E2E8F0;
        border-radius: 8px;
    }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div:hover {
        border-color: rgba(99, 102, 241, 0.5);
    }

    /* ── 品牌区 ── */
    .brand {
        text-align: center;
        padding: 1.8rem 0 1.2rem 0;
        border-bottom: 1px solid rgba(255,255,255,0.06);
        margin-bottom: 1.2rem;
    }
    .brand h1 {
        font-size: 1.6rem;
        font-weight: 700;
        background: linear-gradient(135deg, #818CF8, #38BDF8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
        letter-spacing: 0.02em;
    }
    .brand p {
        color: rgba(255,255,255,0.35);
        font-size: 0.75rem;
        margin-top: 0.25rem;
    }

    /* ── 导航 radio ── */
    div[data-testid="stRadio"] > div {
        gap: 0.15rem;
        flex-direction: column;
    }
    div[data-testid="stRadio"] label {
        display: flex !important;
        width: 100% !important;
        background: transparent !important;
        border: 1px solid rgba(255,255,255,0.08) !important;
        border-radius: 10px !important;
        padding: 0.55rem 1rem !important;
        color: #94A3B8 !important;
        font-size: 0.85rem !important;
        font-weight: 500 !important;
        transition: all 0.2s ease !important;
        margin-bottom: 0.15rem !important;
        cursor: pointer !important;
        box-sizing: border-box !important;
    }
    div[data-testid="stRadio"] label:hover {
        background: rgba(99, 102, 241, 0.2) !important;
        border-color: rgba(99, 102, 241, 0.4) !important;
        color: #E2E8F0 !important;
        transform: translateX(2px);
    }
    /* 隐藏 radio 圆点 */
    div[data-testid="stRadio"] input[type="radio"] {
        display: none !important;
    }
    /* 选中态 - 利用 aria-checked（Streamlit 使用此属性标记选中项） */
    div[data-testid="stRadio"] label[aria-checked="true"] {
        background: rgba(99, 102, 241, 0.25) !important;
        border-color: rgba(99, 102, 241, 0.5) !important;
        border-left: 3px solid #818CF8 !important;
        color: #E2E8F0 !important;
        font-weight: 600 !important;
    }

    /* ── 卡片 ── */
    .card {
        background: white;
        border-radius: 14px;
        padding: 1.4rem 1.5rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.03);
        margin-bottom: 1rem;
        border: 1px solid rgba(0,0,0,0.03);
        transition: box-shadow 0.2s ease;
    }
    .card:hover {
        box-shadow: 0 4px 12px rgba(0,0,0,0.06), 0 1px 3px rgba(0,0,0,0.04);
    }

    /* ── 指标卡 ── */
    .metric-card {
        background: white;
        border-radius: 12px;
        padding: 1rem 0.8rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.03);
        text-align: center;
        border-top: 3px solid #6366F1;
    }
    .metric-card .value {
        font-size: 1.7rem;
        font-weight: 700;
        color: #6366F1;
        line-height: 1.2;
    }
    .metric-card .label {
        font-size: 0.8rem;
        color: #475569;
        margin-top: 0.25rem;
        font-weight: 500;
    }

    /* ── 筛选面板 ── */
    .filter-panel {
        background: white;
        border-radius: 14px;
        padding: 1rem 1.2rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.03);
        border: 1px solid rgba(0,0,0,0.03);
        margin-bottom: 1rem;
    }
    .filter-panel h3 {
        font-size: 0.95rem;
        color: #1A1A2E;
        margin-bottom: 0.8rem;
    }

    /* ── 加载状态 ── */
    .loading {
        text-align: center;
        padding: 2rem;
        color: #94A3B8;
    }

    /* ── Streamlit 元件微调 ── */
    .stSelectbox label, .stMultiSelect label, .stSlider label, .stTextInput label, .stNumberInput label {
        font-size: 0.8rem !important;
        color: #64748B !important;
        font-weight: 500 !important;
    }
    .st-bw { background-color: transparent; }
    div[data-testid="stMetricValue"] { font-weight: 700; color: #1E293B; }
    div[data-testid="stMetricDelta"] { font-size: 0.8rem; }

    /* ── 主按钮（type="primary"）── */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #6366F1, #4F46E5);
        color: white;
        border: none;
        font-weight: 600;
        text-align: center;
    }
    div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #4F46E5, #4338CA);
        transform: none;
        box-shadow: 0 4px 12px rgba(99, 102, 241, 0.3);
    }

    /* ── 分割线 ── */
    hr { border-color: rgba(0,0,0,0.05); margin: 0.5rem 0; }

    /* ── DataFrame ── */
    [data-testid="stDataFrame"] {
        font-size: 0.8rem;
    }
    [data-testid="stDataFrame"] th {
        background: #F8FAFC;
        font-weight: 600;
        color: #475569;
    }

    /* ── expander ── */
    .streamlit-expanderHeader {
        font-size: 0.85rem;
        font-weight: 500;
        color: #475569;
    }

    /* ── 响应式 ── */
    @media (max-width: 768px) {
        .main > div { padding: 0 0.8rem; }
        .block-container { padding-top: 0.8rem !important; }
        .grid-4 { grid-template-columns: repeat(2, 1fr); }
        .grid-2 { grid-template-columns: 1fr; }
    }
</style>
""", unsafe_allow_html=True)

# ── 初始化状态 ───────────────────
from src.frontend.services.state import init as state_init
state_init()

from src.frontend.views.dashboard import render_dashboard
from src.frontend.views.analysis import render_analysis
from src.frontend.views.skill import render_skill_network
from src.frontend.views.evaluator import render_evaluator

# ── 侧边栏 ───────────────────
with st.sidebar:
    st.markdown('<div class="brand"><h1>🔍 职镜</h1><p>薪资分析与职业评估平台</p></div>', unsafe_allow_html=True)

    st.markdown("### 导航")

    # 可扩展：新增页面时只需在此添加
    NAV_ITEMS = [
        ("dashboard", "📊  驾驶舱"),
        ("analysis", "📈  多维分析"),
        ("skill_network", "🔗  技能网络"),
        ("evaluator", "💰  薪资评估器"),
    ]
    NAV_KEYS = [p for p, _ in NAV_ITEMS]
    NAV_MAP = dict(NAV_ITEMS)

    current_page = st.session_state.get("app.page", "dashboard")
    current_idx = NAV_KEYS.index(current_page) if current_page in NAV_KEYS else 0
    selected = st.radio(
        "导航菜单",
        options=NAV_KEYS,
        format_func=lambda x: NAV_MAP.get(x, x),
        index=current_idx,
        key="nav_radio",
        label_visibility="collapsed",
    )
    st.session_state["app.page"] = selected

    st.markdown("---")
    st.markdown(
        "<p style='color: rgba(255,255,255,0.4); font-size: 0.75rem; text-align: center;'>"
        "© 2026 职镜 · 学习研究目的<br>数据来源：公开招聘信息</p>",
        unsafe_allow_html=True,
    )

# ── 页面路由 ───────────────────
current_page = st.session_state.get("app.page", "dashboard")

if current_page == "dashboard":
    render_dashboard()
elif current_page == "analysis":
    render_analysis()
elif current_page == "skill_network":
    render_skill_network()
elif current_page == "evaluator":
    render_evaluator()
