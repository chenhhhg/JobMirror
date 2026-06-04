"""技能网络页面"""

import streamlit as st
import requests

API = "http://localhost:8000"


@st.cache_data(ttl=300)
def fetch_network() -> dict:
    try:
        r = requests.get(f"{API}/skills/network", timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {"nodes": [], "edges": [], "premiums": []}


@st.cache_data(ttl=300)
def fetch_skill_detail(skill: str) -> dict:
    try:
        r = requests.get(f"{API}/skills/{skill}", timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def render_skill_network():
    st.markdown("<h1 style='margin-bottom: 0.3rem;'>🔗 技能需求网络</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>技能共现关系 · 市场溢价 · 需求热度</p>",
                unsafe_allow_html=True)

    from src.frontend.components.charts import skill_network, bar_chart

    data = fetch_network()
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])
    premiums = data.get("premiums", [])

    # ── 布局：左网络 + 右详情 ──
    col1, col2 = st.columns([3, 2])

    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        if nodes and edges:
            fig = skill_network(nodes, edges)
            st.plotly_chart(fig, width='stretch')
        else:
            st.info("💡 技能网络数据加载中，请确保数据包含技能标签")
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 技能详情面板 ──
    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🔍 技能详情")

        if nodes:
            skill_names = sorted([n["name"] for n in nodes])
            selected = st.selectbox("选择技能查看详情", skill_names, key="skill_detail_selector")

            if selected:
                detail = fetch_skill_detail(selected)
                if detail:
                    st.markdown(f"**{detail.get('skill', selected)}**")
                    st.markdown(f"- 出现频次: **{detail.get('count', 0)}** 次")
                    st.markdown(f"- 平均薪资: **{detail.get('avg_salary', 0):.1f}**K")
                    st.markdown(f"- 薪资中位数: **{detail.get('median_salary', 0):.1f}**K")

                    # 共现技能
                    top_co = detail.get("top_co_occurring", [])
                    if top_co:
                        st.markdown("##### 高频共现技能")
                        for item in top_co[:8]:
                            st.markdown(f"- {item['skill']} ({item['count']}次)")
        else:
            st.info("暂无技能数据")
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 技能溢价排行 ──
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 📊 技能溢价排行")
    st.markdown("<p style='color: #8D99AE; font-size:0.85rem;'>"
                "控制城市、行业、经验、学历后，各技能对薪资的边际贡献（Ridge回归系数）</p>",
                unsafe_allow_html=True)

    if premiums:
        top_col, bot_col = st.columns(2)
        with top_col:
            st.markdown("**🏆 溢价最高 TOP 10**")
            top10 = sorted(premiums, key=lambda x: -x["coef"])[:10]
            fig_top = bar_chart(top10, x_field="skill", y_field="coef",
                                title="", y_label="溢价 (K)")
            st.plotly_chart(fig_top, width='stretch')

        with bot_col:
            st.markdown("**📉 溢价最低 TOP 10**")
            bot10 = sorted(premiums, key=lambda x: x["coef"])[:10]
            fig_bot = bar_chart(bot10, x_field="skill", y_field="coef",
                                title="", y_label="溢价 (K)")
            st.plotly_chart(fig_bot, width='stretch')

        # 完整表格
        with st.expander("查看完整溢价排行"):
            premiums_sorted = sorted(premiums, key=lambda x: -abs(x["coef"]))
            import pandas as pd
            pdf = pd.DataFrame(premiums_sorted)
            pdf.columns = ["技能", "溢价系数", "溢价百分比(%)", "频次"]
            st.dataframe(pdf, width='stretch', hide_index=True)
    else:
        st.info("技能溢价数据暂时不可用（需要更多数据支撑）")
    st.markdown('</div>', unsafe_allow_html=True)
