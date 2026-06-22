"""技能需求网络页面"""

import streamlit as st
import pandas as pd
from src.frontend.services.api_client import get
from src.frontend.components.ui import page_header
from src.frontend.services import state


def render_skill_network():
    page_header("🔗 技能需求网络", "技能共现关系 · 市场溢价 · 需求热度")

    from src.frontend.components.charts import skill_network, bar_chart

    data = get("/skills/network", ttl=300)
    nodes = data.get("nodes", []) if data else []
    edges = data.get("edges", []) if data else []
    premiums = data.get("premiums", []) if data else []

    col1, col2 = st.columns([3, 2])

    with col1:
        if nodes and edges:
            fig = skill_network(nodes, edges)
            st.plotly_chart(fig, width='stretch')
        else:
            st.info("💡 技能网络数据加载中，请确保数据包含技能标签")

    with col2:
        st.markdown("### 🔍 技能详情")
        if nodes:
            skill_names = sorted([n["name"] for n in nodes])
            selected = st.selectbox("选择技能查看详情", skill_names, key="skill_detail_selector")
            if selected:
                detail = get(f"/skills/{selected}", ttl=300)
                if detail:
                    st.markdown(f"**{detail.get('skill', selected)}**")
                    st.markdown(f"- 出现频次: **{detail.get('count', 0)}** 次")
                    st.markdown(f"- 平均薪资: **{detail.get('avg_salary', 0):.1f}**K")
                    st.markdown(f"- 薪资中位数: **{detail.get('median_salary', 0):.1f}**K")
                    top_co = detail.get("top_co_occurring", [])
                    if top_co:
                        st.markdown("<h5 style='color:#1E293B;'>高频共现技能</h5>", unsafe_allow_html=True)
                        for item in top_co[:8]:
                            st.markdown(
                                f"<p style='color:#334155;margin:0.1rem 0;'>"
                                f"- {item['skill']} ({item['count']}次)</p>",
                                unsafe_allow_html=True,
                            )
        else:
            st.info("暂无技能数据")


    # ── 技能溢价排行 ──
    st.markdown("### 📊 技能溢价排行")
    st.markdown("<p style='color:#8D99AE;font-size:0.85rem;'>"
                "控制城市、行业、经验、学历后，各技能对薪资的边际贡献（Ridge回归系数）</p>",
                unsafe_allow_html=True)
    if premiums:
        top_col, bot_col = st.columns(2)
        with top_col:
            st.markdown("**🏆 溢价最高 TOP 10**")
            top10 = sorted(premiums, key=lambda x: -x["coef"])[:10]
            fig_top = bar_chart(top10, x_field="skill", y_field="coef", title="", y_label="溢价 (K)")
            st.plotly_chart(fig_top, width='stretch')
        with bot_col:
            st.markdown("**📉 溢价最低 TOP 10**")
            bot10 = sorted(premiums, key=lambda x: x["coef"])[:10]
            fig_bot = bar_chart(bot10, x_field="skill", y_field="coef", title="", y_label="溢价 (K)")
            st.plotly_chart(fig_bot, width='stretch')
        with st.expander("查看完整溢价排行"):
            pdf = pd.DataFrame(sorted(premiums, key=lambda x: -abs(x["coef"])))
            pdf.columns = ["技能", "溢价系数", "溢价百分比(%)", "频次"]
            st.dataframe(pdf, use_container_width=True, hide_index=True)
    else:
        st.info("技能溢价数据暂时不可用（需要更多数据支撑）")

    st.markdown("### 🧪 技能成长模拟器")
    st.caption("基于技能溢价系数进行线性估算，仅供学习规划参考。")

    all_skills = get("/skills/list", params={"min_freq": 5}, ttl=300) or []
    skill_options = [item.get("skill") for item in all_skills if item.get("skill")]
    current_skills = st.multiselect(
        "已掌握技能",
        options=skill_options,
        default=[s for s in ["Python", "SQL"] if s in skill_options],
        key="skill_sim_current",
    )
    target_skills = st.multiselect(
        "计划新增技能",
        options=skill_options,
        default=[],
        key="skill_sim_target",
    )
    col_a, col_b = st.columns(2)
    with col_a:
        current_min = st.number_input("当前月薪下限 (K)", min_value=0.0, max_value=200.0, value=12.0, step=0.5)
    with col_b:
        current_max = st.number_input("当前月薪上限 (K)", min_value=0.0, max_value=300.0, value=18.0, step=0.5)

    if st.button("🚀 开始模拟", use_container_width=True, type="primary"):
        premium_map = {item.get("skill"): item.get("coef", 0) for item in premiums}
        new_effective = [s for s in target_skills if s not in current_skills]
        est_gain = sum(premium_map.get(s, 0) for s in new_effective)
        ranked = sorted(
            [{"skill": s, "gain": premium_map.get(s, 0)} for s in new_effective],
            key=lambda x: x["gain"],
            reverse=True,
        )
        state.set(
            state.SKILL_SIMULATE,
            {
                "effective_skills": new_effective,
                "estimated_gain": est_gain,
                "current_range": (current_min, current_max),
                "next_range": (current_min + est_gain, current_max + est_gain),
                "ranked": ranked,
            },
        )

    sim_result = state.get(state.SKILL_SIMULATE)
    if sim_result:
        prev_min, prev_max = sim_result.get("current_range", (0, 0))
        next_min, next_max = sim_result.get("next_range", (0, 0))
        st.success(f"预计新增技能带来的月薪增益：**+{sim_result.get('estimated_gain', 0):.2f}K**")
        st.markdown(
            f"- 当前薪资区间：`{prev_min:.1f}K - {prev_max:.1f}K`\n"
            f"- 新增技能后：`{next_min:.1f}K - {next_max:.1f}K`"
        )
        st.markdown("**学习优先级建议**")
        ranked_items = sim_result.get("ranked", [])
        if ranked_items:
            for idx, item in enumerate(ranked_items[:6], start=1):
                st.markdown(f"{idx}. `{item['skill']}`  ·  预估增益 `{item['gain']:+.2f}K`")
        else:
            st.info("当前没有新增技能，或新增技能已在已掌握列表中。")
