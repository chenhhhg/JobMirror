"""职镜 - Streamlit 主入口"""

import streamlit as st
import requests

API_BASE = "http://localhost:8000"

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
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;600;700&display=swap');

    * { font-family: 'Noto Sans SC', -apple-system, sans-serif; }

    .main > div { padding: 0 2rem; }

    h1, h2, h3 { color: #2B2D42; font-weight: 600; }

    .stApp {
        background: #F8F9FA;
    }

    /* 侧边栏 */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1A1A2E 0%, #16213E 100%);
    }
    section[data-testid="stSidebar"] .stMarkdown { color: white; }
    section[data-testid="stSidebar"] .stSelectbox label { color: rgba(255,255,255,0.7); }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div {
        background: rgba(255,255,255,0.1);
        border: 1px solid rgba(255,255,255,0.2);
        color: white;
    }

    /* 品牌区 */
    .brand {
        text-align: center;
        padding: 2rem 0 1.5rem 0;
        border-bottom: 1px solid rgba(255,255,255,0.1);
        margin-bottom: 1.5rem;
    }
    .brand h1 {
        font-size: 1.8rem;
        font-weight: 700;
        background: linear-gradient(135deg, #4361EE, #4CC9F0);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
    }
    .brand p {
        color: rgba(255,255,255,0.5);
        font-size: 0.8rem;
        margin-top: 0.3rem;
    }

    /* 导航按钮 */
    div.stButton > button {
        width: 100%;
        background: transparent;
        border: 1px solid rgba(255,255,255,0.15);
        color: rgba(255,255,255,0.7);
        border-radius: 8px;
        padding: 0.5rem 1rem;
        text-align: left;
        font-size: 0.9rem;
        transition: all 0.2s;
    }
    div.stButton > button:hover {
        background: rgba(67, 97, 238, 0.3);
        border-color: #4361EE;
        color: white;
    }
    div.stButton > button:active {
        background: rgba(67, 97, 238, 0.5);
    }

    /* 卡片 */
    .card {
        background: white;
        border-radius: 12px;
        padding: 1.5rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
        margin-bottom: 1rem;
    }

    /* 指标卡 */
    .metric-card {
        background: white;
        border-radius: 12px;
        padding: 1.2rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
        text-align: center;
        border-top: 3px solid #4361EE;
    }
    .metric-card .value {
        font-size: 1.8rem;
        font-weight: 700;
        color: #4361EE;
    }
    .metric-card .label {
        font-size: 0.85rem;
        color: #8D99AE;
        margin-top: 0.3rem;
    }

    /* 筛选面板 */
    .filter-panel {
        background: white;
        border-radius: 12px;
        padding: 1.2rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
    }
    .filter-panel h3 {
        font-size: 1rem;
        color: #2B2D42;
        margin-bottom: 1rem;
    }

    /* 加载状态 */
    .loading {
        text-align: center;
        padding: 2rem;
        color: #8D99AE;
    }

    /* 响应式网格 */
    .grid-4 {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 1rem;
        margin-bottom: 1.5rem;
    }
    .grid-2 {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        gap: 1rem;
        margin-bottom: 1.5rem;
    }
    @media (max-width: 768px) {
        .grid-4 { grid-template-columns: repeat(2, 1fr); }
        .grid-2 { grid-template-columns: 1fr; }
    }
</style>
""", unsafe_allow_html=True)

# ── 侧边栏 ───────────────────
with st.sidebar:
    st.markdown('<div class="brand"><h1>🔍 职镜</h1><p>薪资分析与职业评估平台</p></div>', unsafe_allow_html=True)

    st.markdown("### 导航")

    if st.button("📊  驾驶舱", width='stretch', key="nav_dashboard"):
        st.session_state.page = "dashboard"
    if st.button("📈  多维分析", width='stretch', key="nav_analysis"):
        st.session_state.page = "analysis"
    if st.button("🔗  技能网络", width='stretch', key="nav_skill"):
        st.session_state.page = "skill_network"
    if st.button("💰  薪资评估器", width='stretch', key="nav_evaluator"):
        st.session_state.page = "evaluator"

    st.markdown("---")
    st.markdown(
        "<p style='color: rgba(255,255,255,0.4); font-size: 0.75rem; text-align: center;'>"
        "© 2026 职镜 · 学习研究目的<br>数据来源：公开招聘信息</p>",
        unsafe_allow_html=True,
    )

# ── 页面路由 ───────────────────
if "page" not in st.session_state:
    st.session_state.page = "dashboard"

from src.frontend.pages.dashboard import render_dashboard
from src.frontend.pages.analysis import render_analysis
from src.frontend.pages.skill import render_skill_network
from src.frontend.pages.evaluator import render_evaluator

if st.session_state.page == "dashboard":
    render_dashboard()
elif st.session_state.page == "analysis":
    render_analysis()
elif st.session_state.page == "skill_network":
    render_skill_network()
elif st.session_state.page == "evaluator":
    render_evaluator()
