"""统一状态管理

session_state key 命名约定: {namespace}.{key}
避免跨页面状态冲突。
"""

import streamlit as st

# ── Key 常量 ───────────────────
PAGE = "app.page"
ANALYSIS_PARAMS = "analysis.params"
ANALYSIS_SELECTED = "analysis.selected_modules"
EVAL_RESULT = "eval.result"
EVAL_INPUT = "eval.input"
SKILL_SIMULATE = "skill.simulate_results"
REPORT_INPUT = "report.input"
OFFER_LIST = "offer.list"
ANALYSIS_LAST_APPLY = "analysis.last_apply_at"

_DEFAULTS = {
    PAGE: "dashboard",
    ANALYSIS_PARAMS: {},
    ANALYSIS_SELECTED: [],
    EVAL_RESULT: None,
    EVAL_INPUT: {},
    SKILL_SIMULATE: None,
    REPORT_INPUT: None,
    OFFER_LIST: [],
    ANALYSIS_LAST_APPLY: None,
}


def init():
    """初始化所有 session_state 默认值（应用启动时调用一次）"""
    for key, value in _DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get(key: str):
    """读取 session_state 值"""
    return st.session_state.get(key)


def set(key: str, value):
    """写入 session_state 值"""
    st.session_state[key] = value


def clear(*keys: str):
    """清除指定的 session_state 键"""
    for key in keys:
        if key in st.session_state:
            del st.session_state[key]
