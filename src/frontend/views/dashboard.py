"""驾驶舱页面"""

import streamlit as st
import requests

API = "http://localhost:8000"


def _subtitle(text: str):
    """统一的图表说明文字"""
    st.markdown(
        f'<p style="color:#64748B;font-size:0.8rem;margin-top:-0.3rem;margin-bottom:0.8rem;">{text}</p>',
        unsafe_allow_html=True,
    )


def _check_api() -> tuple:
    """检查 API 是否可达，返回 (ok, msg)"""
    try:
        r = requests.get(f"{API}/health", timeout=3)
        if r.status_code == 200:
            return True, ""
        return False, f"API 返回状态码 {r.status_code}"
    except requests.ConnectionError:
        return False, f"无法连接到 API ({API})，请确认后端已启动"
    except requests.Timeout:
        return False, "API 连接超时"
    except Exception as e:
        return False, str(e)


@st.cache_data(ttl=60, show_spinner="加载数据中...")
def fetch(endpoint: str) -> list:
    try:
        r = requests.get(f"{API}{endpoint}", timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data if isinstance(data, list) else [data]
    except Exception:
        pass
    return []


@st.cache_data(ttl=60, show_spinner="加载 KPI 数据...")
def fetch_kpi() -> dict:
    try:
        r = requests.get(f"{API}/dashboard/kpi", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def _show_error_card(endpoint: str):
    """展示单个模块加载失败提示"""
    st.markdown(
        f'<div style="background:#FFF5F5;border:1px solid #FED7D7;border-radius:8px;padding:1rem;text-align:center;color:#C53030;font-size:0.9rem;">'
        f'⚠️ 数据加载失败<br><span style="font-size:0.8rem;color:#9B2C2C;">{endpoint}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_dashboard():
    st.markdown("<h1 style='margin-bottom: 0.3rem;'>📊 数据驾驶舱</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>城市薪资梯度 · 行业排行 · 经验价值 · 技能需求</p>",
                unsafe_allow_html=True)

    # ── API 健康检查 ──
    api_ok, api_msg = _check_api()
    if not api_ok:
        st.warning(f"⚠️ {api_msg}")
        st.info("💡 请运行 `python scripts/start_all.py` 或 `python scripts/run_api.py` 启动后端")
        st.markdown(
            f'<div style="text-align:center;padding:3rem 1rem;color:#8D99AE;">'
            f'<div style="font-size:3rem;margin-bottom:1rem;">🔌</div>'
            f'<div style="font-size:1.1rem;font-weight:500;">等待后端服务连接...</div>'
            f'<div style="font-size:0.85rem;margin-top:0.5rem;">API 地址: {API}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        return

    # ── KPI 卡片 ──
    kpi = fetch_kpi()

    cols = st.columns(4)
    metrics = [
        ("📋 职位总量", kpi.get("total_jobs", 0), "条", "收录的有效招聘数据"),
        ("🏙️ 覆盖城市", kpi.get("city_count", 0), "个", "主要一二线城市"),
        ("🏢 雇主数量", kpi.get("company_count", 0), "家", "涵盖不同规模企业"),
        ("💰 平均月薪", kpi.get("avg_salary", 0), "K", "月薪均值的市场参考"),
    ]
    for col, (label, value, unit, desc) in zip(cols, metrics):
        with col:
            formatted = f"{value:,.0f}" if isinstance(value, (int, float)) and value >= 1000 else str(
                value)
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="label">{label}</div>'
                f'<div class="value">{formatted}<span style="font-size:0.9rem;color:#64748B;"> {unit}</span></div>'
                f'<div style="font-size:0.7rem;color:#94A3B8;margin-top:0.15rem;">{desc}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<br>", unsafe_allow_html=True)

    # ── 城市热力图 + 行业排行 ──
    from src.frontend.components.charts import city_heatmap, bar_chart, scatter_curve, skill_wordcloud

    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        _subtitle("各目标城市薪资中位数横向对比，颜色越深薪资越高")
        city_data = fetch("/dashboard/city-heatmap")
        if city_data:
            fig = city_heatmap(city_data)
            st.plotly_chart(fig, width='stretch')
        else:
            _show_error_card("/dashboard/city-heatmap")
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        _subtitle("不同行业薪资中位数排名，揭示高薪行业分布")
        ind_data = fetch("/dashboard/industry-top?limit=8")
        if ind_data:
            fig = bar_chart(ind_data, x_field="industry", y_field="median_salary",
                            title="行业薪资 TOP 8", y_label="月薪中位数 (K)")
            st.plotly_chart(fig, width='stretch')
        else:
            _show_error_card("/dashboard/industry-top")
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 经验薪资曲线 + 技能词云 ──
    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        _subtitle("工作经验年限与月薪中位数的对应关系，了解你的薪资增长曲线")
        exp_data = fetch("/dashboard/experience-salary")
        if exp_data:
            fig = scatter_curve(exp_data, x_field="experience_years", y_field="median_salary",
                                title="经验-薪资曲线", fitted_field="mean_salary")
            st.plotly_chart(fig, width='stretch')
        else:
            _show_error_card("/dashboard/experience-salary")
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        _subtitle("招聘市场中出现频率最高的技能关键词")
        wc_data = fetch("/dashboard/skill-wordcloud?limit=50")
        if wc_data:
            fig = skill_wordcloud(wc_data)
            st.plotly_chart(fig, width='stretch')
        else:
            _show_error_card("/dashboard/skill-wordcloud")
        st.markdown('</div>', unsafe_allow_html=True)
