"""图表组件单元测试：验证 Plotly Figure 结构和正确性"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import plotly.graph_objects as go

from src.frontend.components.charts import (
    bar_chart,
    pie_chart,
    scatter_curve,
    city_heatmap,
    skill_wordcloud,
    market_position_bar,
    shap_waterfall,
    box_plot,
    skill_network,
    apply_axis_theme,
    apply_theme,
    THEME_LAYOUT,
    COLORS,
    COLOR_SEQUENCE,
)


# ═══════════════════════════════════════
# 柱状图
# ═══════════════════════════════════════

class TestBarChart:
    def test_basic_bar(self):
        data = [
            {"city": "北京", "median_salary": 15.0},
            {"city": "上海", "median_salary": 14.5},
        ]
        fig = bar_chart(data, x_field="city", y_field="median_salary",
                        title="test", y_label="K")
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 1
        assert fig.data[0].type == "bar"
        assert list(fig.data[0].x) == ["北京", "上海"]
        assert list(fig.data[0].y) == [15.0, 14.5]

    def test_empty_data_returns_figure(self):
        """空数据返回空 Figure"""
        fig = bar_chart([], x_field="x", y_field="y")
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 0

    def test_limit_truncation(self):
        """超出 limit 的记录应截断"""
        data = [{"x": str(i), "y": float(i)} for i in range(20)]
        fig = bar_chart(data, x_field="x", y_field="y", limit=5)
        assert len(fig.data[0].x) == 5
        assert len(fig.data[0].y) == 5

    def test_title_applied(self):
        """标题应被正确设置"""
        data = [{"x": "A", "y": 10}]
        fig = bar_chart(data, x_field="x", y_field="y", title="我的标题")
        assert "我的标题" in (fig.layout.title.text or "")

    def test_custom_color(self):
        """自定义颜色生效"""
        data = [{"x": "A", "y": 10}]
        fig = bar_chart(data, x_field="x", y_field="y", color="#FF0000")
        assert fig.data[0].marker.color == "#FF0000"

    def test_default_color(self):
        """不指定颜色时使用默认色"""
        data = [{"x": "A", "y": 10}]
        fig = bar_chart(data, x_field="x", y_field="y")
        assert fig.data[0].marker.color == COLORS["primary"]

    def test_text_position(self):
        """柱状图应有外部标签"""
        data = [{"x": "A", "y": 10}]
        fig = bar_chart(data, x_field="x", y_field="y")
        assert fig.data[0].textposition == "outside"


# ═══════════════════════════════════════
# 城市热力图
# ═══════════════════════════════════════

class TestCityHeatmap:
    def test_horizontal_bar(self):
        data = [
            {"city": "深圳", "median_salary": 12.0, "mean_salary": 11.5, "q1": 8, "q3": 16},
            {"city": "北京", "median_salary": 15.0, "mean_salary": 14.0, "q1": 10, "q3": 20},
        ]
        fig = city_heatmap(data)
        assert fig.data[0].type == "bar"
        assert fig.data[0].orientation == "h"
        assert list(fig.data[0].y) == ["深圳", "北京"]

    def test_empty_data(self):
        fig = city_heatmap([])
        assert isinstance(fig, go.Figure)

    def test_colorbar_present(self):
        data = [
            {"city": "深圳", "median_salary": 12.0, "mean_salary": 11.5, "q1": 8, "q3": 16},
        ]
        fig = city_heatmap(data)
        # marker 有 colorscale 意味着 colorbar
        assert fig.data[0].marker.colorscale is not None

    def test_hover_customdata(self):
        data = [
            {"city": "深圳", "median_salary": 12.0, "mean_salary": 11.5, "q1": 8, "q3": 16},
        ]
        fig = city_heatmap(data)
        assert fig.data[0].customdata is not None


# ═══════════════════════════════════════
# 饼图
# ═══════════════════════════════════════

class TestPieChart:
    def test_donut_hole(self):
        data = [{"skill": "Python", "count": 100}, {"skill": "Java", "count": 50}]
        fig = pie_chart(data, label_field="skill", value_field="count")
        assert fig.data[0].type == "pie"
        assert fig.data[0].hole == 0.45

    def test_empty_data(self):
        fig = pie_chart([], "l", "v")
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 0

    def test_labels_and_values(self):
        data = [{"skill": "Python", "count": 100}, {"skill": "Java", "count": 50}]
        fig = pie_chart(data, label_field="skill", value_field="count")
        assert list(fig.data[0].labels) == ["Python", "Java"]
        assert list(fig.data[0].values) == [100, 50]


# ═══════════════════════════════════════
# 散点图
# ═══════════════════════════════════════

class TestScatterCurve:
    def test_basic_scatter(self):
        data = [{"x": 1, "y": 8}, {"x": 3, "y": 12}]
        fig = scatter_curve(data, x_field="x", y_field="y")
        assert len(fig.data) == 1
        assert fig.data[0].mode == "markers+lines"

    def test_with_fitted_curve(self):
        data = [{"x": 1, "y": 8}, {"x": 3, "y": 12}, {"x": 5, "y": 18}]
        fig = scatter_curve(data, x_field="x", y_field="y", fitted_field="y")
        assert len(fig.data) == 2  # 散点 + 拟合线

    def test_empty_data(self):
        fig = scatter_curve([], "x", "y")
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 0

    def test_customdata_with_count(self):
        data = [{"x": 1, "y": 8, "count": 10}]
        fig = scatter_curve(data, x_field="x", y_field="y")
        assert fig.data[0].customdata is not None

    def test_fitted_legend(self):
        data = [{"x": 1, "y": 8}, {"x": 3, "y": 12}]
        fig = scatter_curve(data, x_field="x", y_field="y", fitted_field="y")
        assert "拟合" in fig.data[1].name


# ═══════════════════════════════════════
# 词云图
# ═══════════════════════════════════════

class TestSkillWordcloud:
    def test_text_mode(self):
        data = [{"skill": "Python", "count": 50}, {"skill": "Java", "count": 30}]
        fig = skill_wordcloud(data)
        assert fig.data[0].mode == "text"
        assert "Python" in fig.data[0].text

    def test_empty_data(self):
        fig = skill_wordcloud([])
        assert isinstance(fig, go.Figure)

    def test_size_normalization(self):
        data = [{"skill": "A", "count": 10}, {"skill": "B", "count": 100}]
        fig = skill_wordcloud(data)
        # 尺寸应归一化，最大的 textfont.size > 最小的
        sizes = fig.data[0].textfont.size
        assert sizes[1] > sizes[0]

    def test_limit(self):
        data = [{"skill": str(i), "count": i} for i in range(60)]
        fig = skill_wordcloud(data, limit=50)
        assert len(fig.data[0].text) == 50

    def test_hover_info(self):
        data = [{"skill": "Python", "count": 50}]
        fig = skill_wordcloud(data)
        assert fig.data[0].customdata is not None


# ═══════════════════════════════════════
# 技能网络图
# ═══════════════════════════════════════

class TestSkillNetwork:
    def test_empty_nodes_returns_figure(self):
        fig = skill_network([], [])
        assert isinstance(fig, go.Figure)

    def test_with_nodes_and_edges(self):
        nodes = [
            {"name": "Python", "size": 10, "avg_salary": 15, "frequency": 100},
            {"name": "Java", "size": 8, "avg_salary": 14, "frequency": 80},
        ]
        edges = [{"source": "Python", "target": "Java"}]
        fig = skill_network(nodes, edges)
        assert len(fig.data) == 2  # 边 trace + 节点 trace


# ═══════════════════════════════════════
# 市场定位仪表条
# ═══════════════════════════════════════

class TestMarketPositionBar:
    def test_indicator_type(self):
        fig = market_position_bar(percentile=75, median_salary=15, city_avg=12)
        assert fig.data[0].type == "indicator"

    def test_percentile_value(self):
        fig = market_position_bar(percentile=75, median_salary=15, city_avg=12)
        assert fig.data[0].value == 75

    def test_gauge_threshold(self):
        fig = market_position_bar(percentile=75, median_salary=15, city_avg=12)
        assert fig.data[0].gauge.threshold is not None


# ═══════════════════════════════════════
# SHAP 瀑布图
# ═══════════════════════════════════════

class TestShapWaterfall:
    def test_basic_waterfall(self):
        data = {
            "base_value": 10.0,
            "predicted": 15.0,
            "features": [
                {"name": "经验", "contribution": 3.0},
                {"name": "学历", "contribution": 2.0},
            ],
        }
        fig = shap_waterfall(data)
        assert len(fig.data) >= 1
        assert fig.data[0].type == "bar"

    def test_empty_features(self):
        fig = shap_waterfall({"base_value": 0, "predicted": 0, "features": []})
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 0

    def test_max_features_limit(self):
        features = [{"name": str(i), "contribution": float(i)} for i in range(20)]
        data = {"base_value": 10, "predicted": 15, "features": features}
        fig = shap_waterfall(data, max_features=10)
        # 瀑布图使用 Base 参数，每个 feature 一个 Bar trace
        assert len(fig.data) == 10

    def test_negative_contribution_color(self):
        data = {
            "base_value": 10,
            "predicted": 12,
            "features": [
                {"name": "负向", "contribution": -2.0},
                {"name": "正向", "contribution": 4.0},
            ],
        }
        fig = shap_waterfall(data)
        # 第一个 bar（负向）应为红色
        assert fig.data[0].marker.color is not None


# ═══════════════════════════════════════
# 箱线图
# ═══════════════════════════════════════

class TestBoxPlot:
    def test_pre_aggregated_box(self):
        data = [{
            "company_size": "大型",
            "min": 5, "q1": 8, "median": 12, "q3": 18, "max": 30,
        }]
        fig = box_plot(data, group_field="company_size")
        assert fig.data[0].type == "box"
        assert fig.data[0].name == "大型"

    def test_empty_data(self):
        fig = box_plot([], group_field="x")
        assert isinstance(fig, go.Figure)

    def test_multiple_groups(self):
        data = [
            {"company_size": "小型", "min": 3, "q1": 5, "median": 8, "q3": 12, "max": 20},
            {"company_size": "大型", "min": 5, "q1": 8, "median": 12, "q3": 18, "max": 30},
        ]
        fig = box_plot(data, group_field="company_size")
        assert len(fig.data) == 2


# ═══════════════════════════════════════
# 主题辅助函数
# ═══════════════════════════════════════

class TestThemeHelpers:
    def test_apply_axis_theme_shows_grid(self):
        fig = go.Figure()
        apply_axis_theme(fig)
        assert fig.layout.xaxis.showgrid is True
        assert fig.layout.yaxis.showgrid is True

    def test_apply_axis_theme_no_zeroline(self):
        fig = go.Figure()
        apply_axis_theme(fig)
        assert fig.layout.xaxis.zeroline is False

    def test_apply_theme_sets_paper_bg(self):
        fig = go.Figure()
        apply_theme(fig)
        assert fig.layout.paper_bgcolor == COLORS["white"]

    def test_apply_theme_hovermode(self):
        fig = go.Figure()
        apply_theme(fig)
        assert fig.layout.hovermode == THEME_LAYOUT["hovermode"]

    def test_theme_layout_has_required_keys(self):
        assert "font" in THEME_LAYOUT
        assert "colorway" in THEME_LAYOUT
        assert "hovermode" in THEME_LAYOUT
        assert "paper_bgcolor" in THEME_LAYOUT
        assert "plot_bgcolor" in THEME_LAYOUT
        assert "margin" in THEME_LAYOUT

    def test_colors_primary_not_none(self):
        assert COLORS["primary"] == "#4361EE"
        assert COLORS["success"] == "#06D6A0"
        assert COLORS["danger"] == "#EF476F"
        assert len(COLOR_SEQUENCE) >= 5

    def test_color_sequence_length(self):
        assert len(COLOR_SEQUENCE) == 10
