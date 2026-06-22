"""职业画像报告页面"""

import streamlit as st
import pandas as pd

from src.frontend.components.ui import page_header, summary_badges, state_empty
from src.frontend.components.charts import market_position_bar, shap_waterfall
from src.frontend.services.api_client import get
from src.frontend.services import state


def _skill_gap_analysis(user_skills: list[str]) -> list[dict]:
    """基于 skills/list + premiums 估算缺失技能优先级"""
    all_skills = get("/skills/list", params={"min_freq": 5}, ttl=300) or []
    network = get("/skills/network", ttl=300) or {}
    premium_map = {item.get("skill"): item.get("coef", 0) for item in network.get("premiums", [])}

    user_skill_set = {s.strip().lower() for s in user_skills if s}
    missing = []
    for item in all_skills:
        skill_name = item.get("skill", "")
        if not skill_name:
            continue
        if skill_name.strip().lower() in user_skill_set:
            continue
        missing.append({
            "skill": skill_name,
            "coef": premium_map.get(skill_name, 0),
            "count": item.get("count", 0),
            "priority_score": premium_map.get(skill_name, 0) * (item.get("count", 0) ** 0.5),
        })
    missing.sort(key=lambda x: x["priority_score"], reverse=True)
    return missing[:12]


def _learning_plan(missing_skills: list[dict]) -> dict:
    """按优先级拆分 30/60/90 天计划"""
    names = [m["skill"] for m in missing_skills[:9]]
    return {
        "30天": names[:3],
        "60天": names[3:6],
        "90天": names[6:9],
    }


def _report_text(input_data: dict, result: dict, plan: dict) -> str:
    prediction = result.get("prediction", {})
    market = result.get("market_position", {})
    return (
        f"职业画像报告\n"
        f"- 城市: {input_data.get('city', '-')}\n"
        f"- 目标岗位: {input_data.get('title', '-')}\n"
        f"- 经验: {input_data.get('experience_years', '-') } 年\n"
        f"- 预测月薪中位数: {prediction.get('median', 0):.1f}K\n"
        f"- 市场百分位: {market.get('percentile', 0):.0f}%\n"
        f"- 竞争力等级: {market.get('level', '-')}\n"
        f"- 30天建议: {', '.join(plan['30天']) if plan['30天'] else '-'}\n"
        f"- 60天建议: {', '.join(plan['60天']) if plan['60天'] else '-'}\n"
        f"- 90天建议: {', '.join(plan['90天']) if plan['90天'] else '-'}\n"
    )


def render_report():
    page_header("🧾 职业画像报告", "薪资预测 · 市场定位 · 技能缺口 · 学习路径")

    payload = state.get(state.REPORT_INPUT)
    if not payload:
        state_empty("请先在薪资评估器完成评估，再生成职业画像报告")
        return

    result = payload.get("result", {})
    input_data = payload.get("input", {})
    prediction = result.get("prediction", {})
    market = result.get("market_position", {})
    shap_data = result.get("shap_data", {})
    similar = result.get("similar_jobs", [])
    user_skills = input_data.get("skills", [])

    badges = [
        f"预测中位数 {prediction.get('median', 0):.1f}K",
        f"市场分位 {market.get('percentile', 0):.0f}%",
        f"竞争力 {market.get('level', '未知')}",
    ]
    summary_badges(badges)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("下限 (P20)", f"{prediction.get('p20', 0):.1f}K")
    with col2:
        st.metric("预测中位数", f"{prediction.get('median', 0):.1f}K")
    with col3:
        st.metric("上限 (P80)", f"{prediction.get('p80', 0):.1f}K")

    fig_market = market_position_bar(
        market.get("percentile", 50),
        prediction.get("median", 0),
        market.get("city_avg_salary", 0),
    )
    st.plotly_chart(fig_market, width="stretch")

    if shap_data and shap_data.get("features"):
        st.markdown("### 🔍 薪资影响因素")
        fig_shap = shap_waterfall(shap_data)
        st.plotly_chart(fig_shap, width="stretch")

    missing_skills = _skill_gap_analysis(user_skills)
    plan = _learning_plan(missing_skills)

    st.markdown("### 🛠️ 技能缺口（优先级）")
    if missing_skills:
        mdf = pd.DataFrame(missing_skills)[["skill", "coef", "count", "priority_score"]]
        mdf.columns = ["技能", "预估溢价系数(K)", "出现频次", "优先级分数"]
        st.dataframe(mdf, use_container_width=True, hide_index=True)
    else:
        state_empty("当前未发现显著技能缺口")

    st.markdown("### 📈 30/60/90 天学习路径")
    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown("**30天（优先打底）**")
        for item in plan["30天"]:
            st.markdown(f"- {item}")
    with p2:
        st.markdown("**60天（组合提升）**")
        for item in plan["60天"]:
            st.markdown(f"- {item}")
    with p3:
        st.markdown("**90天（高阶突破）**")
        for item in plan["90天"]:
            st.markdown(f"- {item}")

    if similar:
        st.markdown("### 📋 相似真实职位")
        sdf = pd.DataFrame(similar)
        col_map = {
            "title": "职位",
            "company": "公司",
            "salary_min_k": "月薪下限(K)",
            "salary_max_k": "月薪上限(K)",
            "experience_years": "经验(年)",
            "education": "学历",
        }
        sdf = sdf.rename(columns=col_map)
        keep_cols = [c for c in col_map.values() if c in sdf.columns]
        st.dataframe(sdf[keep_cols], use_container_width=True, hide_index=True)

    st.markdown("### 📌 报告摘要文本")
    st.code(_report_text(input_data, result, plan), language="text")
    st.caption("说明：技能增益为统计估算值，非个体薪资承诺。")

