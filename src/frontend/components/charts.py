"""Plotly 图表封装组件 — 统一样式主题"""

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from typing import List, Optional, Dict, Any

# ── 全局配色 ───────────────────
COLORS = {
    "primary": "#4361EE",       # 主色-靛蓝
    "secondary": "#3F8CFF",     # 辅色-亮蓝
    "accent": "#F72585",        # 强调-粉紫
    "success": "#06D6A0",       # 成功-青绿
    "warning": "#FFD166",       # 警告-暖黄
    "danger": "#EF476F",        # 危险-玫红
    "bg": "#F8F9FA",            # 背景
    "text": "#2B2D42",          # 文字
    "muted": "#8D99AE",         # 辅助文字
    "white": "#FFFFFF",
}

COLOR_SEQUENCE = [
    "#4361EE", "#3F8CFF", "#06D6A0", "#F72585",
    "#FFD166", "#EF476F", "#7209B7", "#4CC9F0",
    "#F77F00", "#2EC4B6",
]

THEME_LAYOUT = dict(
    font={"family": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", "color": COLORS["text"]},
    paper_bgcolor=COLORS["white"],
    plot_bgcolor=COLORS["white"],
    margin=dict(l=40, r=20, t=30, b=40),
    hovermode="closest",
    colorway=COLOR_SEQUENCE,
    template="plotly_white",
)


def apply_axis_theme(fig: go.Figure) -> go.Figure:
    """对已有 figure 应用统一的轴样式"""
    fig.update_xaxes(
        showgrid=True, gridcolor="#EEEEEE", gridwidth=1,
        zeroline=False, title_font_size=13,
        tickfont=dict(color=COLORS["text"], size=12),
        title_font=dict(color=COLORS["text"], size=13),
    )
    fig.update_yaxes(
        showgrid=True, gridcolor="#EEEEEE", gridwidth=1,
        zeroline=False, title_font_size=13,
        tickfont=dict(color=COLORS["text"], size=12),
        title_font=dict(color=COLORS["text"], size=13),
    )
    return fig


def apply_theme(fig: go.Figure) -> go.Figure:
    """对已有 figure 应用全局主题"""
    fig.update_layout(**THEME_LAYOUT)
    return fig


# ═══════════════════════════════════════
# KPI 卡片
# ═══════════════════════════════════════

def kpi_card(title: str, value: Any, delta: Optional[str] = None, prefix: str = "", suffix: str = "") -> go.Figure:
    """单个 KPI 指标卡（用 Indicator 图实现）"""
    fig = go.Figure()
    formatted = f"{prefix}{value}{suffix}"
    fig.add_trace(go.Indicator(
        mode="number+delta" if delta else "number",
        value=float(value),
        number={"font": {"size": 36, "color": COLORS["primary"]}, "valueformat": ",.1f"},
        delta={"reference": 0, "valueformat": ".1f", "suffix": suffix} if delta else None,
        title={"text": f"<b>{title}</b>", "font": {"size": 14, "color": COLORS["muted"]}},
        domain={"x": [0, 1], "y": [0, 1]},
    ))
    fig.update_layout(
        **THEME_LAYOUT,
        height=140,
        margin=dict(l=10, r=10, t=40, b=10),
        paper_bgcolor=COLORS["white"],
    )
    return fig


# ═══════════════════════════════════════
# 城市热力图
# ═══════════════════════════════════════

def city_heatmap(data: List[dict]) -> go.Figure:
    """城市薪资热力图"""
    df = pd.DataFrame(data)
    if df.empty:
        return go.Figure()

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["median_salary"],
        y=df["city"],
        orientation="h",
        marker=dict(
            color=df["median_salary"],
            colorscale=["#E8F0FE", "#4361EE", "#3A0CA3"],
            showscale=True,
            colorbar=dict(title="K", len=0.6),
        ),
        text=df["median_salary"].round(1),
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>中位数: %{x:.1f}K<br>均值: %{customdata[0]:.1f}K<br>Q1: %{customdata[1]:.1f} / Q3: %{customdata[2]:.1f}<extra></extra>",
        customdata=df[["mean_salary", "q1", "q3"]].values,
    ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text="<b>城市薪资排行</b>", font_size=16),
        xaxis_title="月薪中位数 (K)",
        height=450,
    )
    apply_axis_theme(fig)
    fig.update_yaxes(autorange="reversed")
    return fig


# ═══════════════════════════════════════
# 柱状图
# ═══════════════════════════════════════

def bar_chart(data: List[dict], x_field: str, y_field: str,
              title: str = "", y_label: str = "", color: str = None,
              limit: int = 10) -> go.Figure:
    """通用柱状图"""
    df = pd.DataFrame(data).head(limit)
    if df.empty:
        return go.Figure()

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df[x_field],
        y=df[y_field],
        marker_color=color or COLOR_SEQUENCE[0],
        text=df[y_field].round(1),
        textposition="outside",
        hovertemplate="<b>%{x}</b><br>%{y:.1f}K<extra></extra>",
    ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text=f"<b>{title}</b>", font_size=16),
        xaxis_title="",
        yaxis_title=y_label or "月薪中位数 (K)",
        height=400,
    )
    apply_axis_theme(fig)
    return fig


# ═══════════════════════════════════════
# 散点图
# ═══════════════════════════════════════

def scatter_curve(data: List[dict], x_field: str, y_field: str,
                  title: str = "", fitted_field: Optional[str] = None) -> go.Figure:
    """散点图 + 可选的拟合曲线"""
    df = pd.DataFrame(data)
    if df.empty:
        return go.Figure()

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df[x_field], y=df[y_field], mode="markers+lines",
        name="中位数薪资",
        marker=dict(color=COLORS["primary"], size=8),
        line=dict(color=COLORS["primary"], width=2, dash="dot"),
        hovertemplate="<b>%{x}年</b><br>中位数: %{y:.1f}K<br>样本: %{customdata}<extra></extra>",
        customdata=df[["count"]].values if "count" in df.columns else None,
    ))
    if fitted_field and fitted_field in df.columns:
        fig.add_trace(go.Scatter(
            x=df[x_field], y=df[fitted_field], mode="lines",
            name="拟合曲线 (3次多项式)",
            line=dict(color=COLORS["accent"], width=2),
            hovertemplate="拟合: %{y:.1f}K<extra></extra>",
        ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text=f"<b>{title}</b>", font_size=16),
        xaxis_title="经验年数",
        yaxis_title="月薪 (K)",
        height=400,
        legend=dict(orientation="h", y=1.02, x=0),
    )
    apply_axis_theme(fig)
    return fig


# ═══════════════════════════════════════
# 饼图
# ═══════════════════════════════════════

def pie_chart(data: List[dict], label_field: str, value_field: str,
              title: str = "") -> go.Figure:
    """饼图/环形图"""
    df = pd.DataFrame(data)
    if df.empty:
        return go.Figure()

    fig = go.Figure()
    fig.add_trace(go.Pie(
        labels=df[label_field], values=df[value_field],
        hole=0.45,
        marker=dict(colors=COLOR_SEQUENCE[:len(df)]),
        textinfo="label+percent",
        textposition="outside",
        hovertemplate="<b>%{label}</b><br>%{value} 个<br>占比: %{percent}<extra></extra>",
    ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text=f"<b>{title}</b>", font_size=16),
        height=350,
        showlegend=False,
    )
    return fig


# ═══════════════════════════════════════
# 箱线图
# ═══════════════════════════════════════

def box_plot(data: List[dict], group_field: str, min_field: str = "min",
             q1_field: str = "q1", median_field: str = "median",
             q3_field: str = "q3", max_field: str = "max",
             title: str = "") -> go.Figure:
    """箱线图（基于预聚合数据）"""
    if not data:
        return go.Figure()

    fig = go.Figure()
    for item in data:
        fig.add_trace(go.Box(
            name=item[group_field],
            q1=[item[q1_field]],
            median=[item[median_field]],
            q3=[item[q3_field]],
            lowerfence=[item[min_field]],
            upperfence=[item[max_field]],
            boxmean=True,
            marker_color=COLORS["primary"],
            line=dict(color=COLORS["text"]),
            whiskerwidth=0.5,
        ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text=f"<b>{title}</b>", font_size=16),
        yaxis_title="月薪 (K)",
        height=400,
        showlegend=False,
    )
    apply_axis_theme(fig)
    return fig


# ═══════════════════════════════════════
# 词云（Plotly 散点模拟）
# ═══════════════════════════════════════

def skill_wordcloud(data: List[dict], limit: int = 50) -> go.Figure:
    """技能词云图（通过散点图模拟大小和颜色）"""
    df = pd.DataFrame(data).head(limit)
    if df.empty:
        return go.Figure()

    # 归一化字体大小
    max_c = df["count"].max()
    min_c = df["count"].min()
    df["size"] = df["count"].apply(
        lambda x: 12 + 28 * (x - min_c) / (max_c - min_c + 1)
    )

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=[i % 8 for i in range(len(df))],
        y=[i // 8 for i in range(len(df))],
        mode="text",
        text=df["skill"],
        textfont=dict(
            size=df["size"],
            color=[COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)] for i in range(len(df))],
        ),
        hovertemplate="<b>%{text}</b><br>出现: %{customdata} 次<extra></extra>",
        customdata=df[["count"]].values,
    ))
    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text="<b>技能高频词云</b>", font_size=16),
        height=350,
    )
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False)
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False)
    return fig


# ═══════════════════════════════════════
# 力导向网络图
# ═══════════════════════════════════════

def skill_network(nodes: List[dict], edges: List[dict],
                  width: int = 700, height: int = 600) -> go.Figure:
    """技能共现网络图"""
    if not nodes or not edges:
        return go.Figure()

    # 构建节点字典
    node_map = {n["name"]: n for n in nodes}
    node_names = list(node_map.keys())
    node_idx = {n: i for i, n in enumerate(node_names)}

    # 节点属性
    node_sizes = [max(8, min(node_map[n].get("size", 10) * 0.5, 40)) for n in node_names]
    node_colors = [node_map[n].get("avg_salary", 0) for n in node_names]

    # 边的索引
    edge_x, edge_y = [], []
    for e in edges:
        if e["source"] in node_idx and e["target"] in node_idx:
            x0, y0 = 0, 0
            x1, y1 = 0, 0
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])

    fig = go.Figure()

    # 边
    fig.add_trace(go.Scatter(
        x=edge_x, y=edge_y,
        mode="lines",
        line=dict(color="#DDDDDD", width=1),
        hoverinfo="none",
        showlegend=False,
    ))

    # 节点（用模拟布局 — 实际应用需配合 spring 布局或前端计算）
    # 简单圆形布局
    import math
    n = len(node_names)
    positions = {}
    for i, name in enumerate(node_names):
        angle = 2 * math.pi * i / n
        r = 200 + node_sizes[i] * 2
        positions[name] = (math.cos(angle) * r, math.sin(angle) * r)

    nx = [positions[n][0] for n in node_names]
    ny = [positions[n][1] for n in node_names]

    # 重新构建边连线
    ex, ey = [], []
    for e in edges:
        if e["source"] in positions and e["target"] in positions:
            ex.extend([positions[e["source"]][0], positions[e["target"]][0], None])
            ey.extend([positions[e["source"]][1], positions[e["target"]][1], None])

    fig.data = []  # 清除
    fig.add_trace(go.Scatter(
        x=ex, y=ey,
        mode="lines",
        line=dict(color="rgba(200,200,200,0.4)", width=1),
        hoverinfo="none",
        showlegend=False,
    ))

    fig.add_trace(go.Scatter(
        x=nx, y=ny,
        mode="markers+text",
        marker=dict(
            size=node_sizes,
            color=node_colors,
            colorscale=["#E8F0FE", "#4361EE", "#3A0CA3"],
            showscale=True,
            colorbar=dict(title="平均薪资 (K)", len=0.4),
            line=dict(color="white", width=1),
        ),
        text=node_names,
        textposition="middle center",
        textfont=dict(size=9, color="white"),
        hovertemplate="<b>%{text}</b><br>频次: %{customdata[0]}<br>平均薪资: %{customdata[1]:.1f}K<extra></extra>",
        customdata=[[node_map[n].get("frequency", 0), node_map[n].get("avg_salary", 0)] for n in node_names],
        showlegend=False,
    ))

    fig.update_layout(
        **THEME_LAYOUT,
        title=dict(text="<b>技能共现网络</b>", font_size=16),
        width=width,
        height=height,
    )
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False)
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False)
    return fig


# ═══════════════════════════════════════
# SHAP 瀑布图
# ═══════════════════════════════════════

def shap_waterfall(shap_data: dict, max_features: int = 10) -> go.Figure:
    """SHAP 瀑布图"""
    features = shap_data.get("features", [])
    if not features:
        return go.Figure()

    features = sorted(features, key=lambda x: -abs(x.get("contribution", 0)))[:max_features]
    base = shap_data.get("base_value", 0)
    predicted = shap_data.get("predicted", 0)

    names = [f["name"] for f in features]
    values = [f["contribution"] for f in features]
    colors = [COLORS["danger"] if v < 0 else COLORS["success"] for v in values]

    # 累积
    cumulative = [base]
    for v in values:
        cumulative.append(cumulative[-1] + v)

    fig = go.Figure()
    for i, (name, val) in enumerate(zip(names, values)):
        fig.add_trace(go.Bar(
            x=[val],
            y=[name],
            orientation="h",
            marker_color=colors[i],
            base=cumulative[i],
            text=f"{val:+.1f}K",
            textposition="outside",
            hovertemplate=f"<b>{name}</b><br>贡献: {val:+.1f}K<br>累计: {cumulative[i+1]:.1f}K<extra></extra>",
            showlegend=False,
        ))

    # 基线标记
    fig.add_vline(x=base, line=dict(color=COLORS["muted"], width=1, dash="dash"))

    fig.update_layout(
        **{k: v for k, v in THEME_LAYOUT.items() if k != "margin"},
        title=dict(text=f"<b>薪资影响因素</b> (预测: {predicted:.1f}K)", font_size=14),
        xaxis_title=f"贡献值 (K)  基线: {base:.1f}K",
        height=max(200, 30 * len(features) + 80),
        margin=dict(l=120, r=60, t=50, b=30),
        barmode="relative",
    )
    apply_axis_theme(fig)
    return fig


# ═══════════════════════════════════════
# 市场定位条
# ═══════════════════════════════════════

def market_position_bar(percentile: float, median_salary: float,
                        city_avg: float) -> go.Figure:
    """市场定位仪表条"""
    fig = go.Figure()
    fig.add_trace(go.Indicator(
        mode="gauge+number+delta",
        value=percentile,
        number={"suffix": "%", "font": {"size": 24, "color": COLORS["primary"]}},
        delta={"reference": 50, "valueformat": ".1f", "suffix": "%"},
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickcolor=COLORS["muted"]),
            bar=dict(color=COLORS["primary"]),
            steps=[
                dict(range=[0, 25], color="#FEE2E2"),
                dict(range=[25, 50], color="#FEF3C7"),
                dict(range=[50, 75], color="#DBEAFE"),
                dict(range=[75, 100], color="#D1FAE5"),
            ],
            threshold=dict(
                line=dict(color="red", width=2),
                thickness=0.75,
                value=percentile,
            ),
        ),
        title=dict(
            text=f"<b>市场定位</b><br>你的薪资超过 {percentile:.0f}% 同城求职者",
            font=dict(size=13, color=COLORS["muted"]),
        ),
    ))
    fig.update_layout(
        height=250,
        margin=dict(l=30, r=30, t=60, b=20),
        paper_bgcolor=COLORS["white"],
    )
    return fig
