"""多维分析页面"""

import streamlit as st
import requests
import pandas as pd

API = "http://localhost:8000"


@st.cache_data(ttl=300)
def fetch_cities() -> list:
    try:
        r = requests.get(f"{API}/dashboard/city-heatmap", timeout=5)
        if r.status_code == 200:
            return [item["city"] for item in r.json()]
    except Exception:
        pass
    return []


@st.cache_data(ttl=300)
def fetch_overview(city: str = None, industry: str = None,
                   exp_min: float = None, exp_max: float = None,
                   education: int = None) -> dict:
    params = {}
    if city and city != "全部": params["city"] = city
    if industry and industry != "全部": params["industry"] = industry
    if exp_min is not None and exp_min > 0: params["exp_min"] = exp_min
    if exp_max is not None and exp_max < 30: params["exp_max"] = exp_max
    if education and education > 0: params["education"] = education
    try:
        r = requests.get(f"{API}/analysis/overview", params=params, timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def render_analysis():
    st.markdown("<h1 style='margin-bottom: 0.3rem;'>📈 多维分析</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>按条件筛选 · 联动展示 · 深入洞察</p>",
                unsafe_allow_html=True)

    from src.frontend.components.charts import bar_chart, scatter_curve, pie_chart, box_plot

    cities = fetch_cities()
    cities.insert(0, "全部")

    # ── 筛选面板 ──
    st.markdown('<div class="filter-panel">', unsafe_allow_html=True)
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        selected_city = st.selectbox("🏙️ 城市", cities, index=0)
    with col2:
        exp_range = st.slider("📅 经验年数", 0, 20, (0, 20))
    with col3:
        edu_map = {"全部": 0, "大专及以上": 2, "本科及以上": 3, "硕士及以上": 4}
        edu_label = st.selectbox("🎓 学历要求", list(edu_map.keys()), index=2)
    with col4:
        st.markdown("<br>", unsafe_allow_html=True)
        apply = st.button("🔄 应用筛选", type="primary", use_container_width=True)
    st.markdown('</div>', unsafe_allow_html=True)

    # ── 加载数据 ──
    if apply:
        st.session_state.analysis_params = {
            "city": selected_city,
            "exp_min": exp_range[0],
            "exp_max": exp_range[1],
            "education": edu_map[edu_label],
        }

    params = st.session_state.get("analysis_params", {})
    data = fetch_overview(**params)

    if not data or data.get("total", 0) == 0:
        st.info("💡 当前筛选条件下没有数据，请调整筛选条件")
        return

    total = data.get("total", 0)
    st.markdown(f"<p style='color: #8D99AE;'>共 <b>{total}</b> 条匹配记录</p>", unsafe_allow_html=True)

    # ── 图表行 1 ──
    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        sd = data.get("salary_distribution", {})
        salary_df = pd.DataFrame([
            {"统计量": "最小值", "值": sd.get("min", 0)},
            {"统计量": "25%", "值": sd.get("25%", 0)},
            {"统计量": "中位数", "值": sd.get("50%", 0)},
            {"统计量": "75%", "值": sd.get("75%", 0)},
            {"统计量": "最大值", "值": sd.get("max", 0)},
            {"统计量": "均值", "值": sd.get("mean", 0)},
        ])
        fig = bar_chart(salary_df.to_dict("records"), x_field="统计量", y_field="值",
                        title="薪资分布概况", y_label="月薪 (K)")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        edu_data = data.get("education_distribution", [])
        fig = pie_chart(edu_data, label_field="label", value_field="count",
                        title="学历分布")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 图表行 2 ──
    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        scatter_data = data.get("experience_scatter", [])
        fig = scatter_curve(scatter_data[:200], x_field="experience_years",
                            y_field="salary_min_k",
                            title="经验-薪资散点图")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        size_data = data.get("company_size_box", [])
        fig = box_plot(size_data, group_field="company_size",
                       title="公司规模-薪资分布")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)
