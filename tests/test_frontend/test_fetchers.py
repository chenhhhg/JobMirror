"""数据获取层测试：模拟 HTTP 请求，验证缓存和错误处理

注意：@st.cache_data 会缓存结果，每个测试用例必须使用唯一 endpoint。
对于无参函数 (fetch_kpi)，用 cache.clear() 隔离。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import requests
import requests_mock
import streamlit as st

from src.frontend.views.dashboard import fetch, fetch_kpi, _check_api

API = "http://localhost:8000"
_COUNTER = 0


def _unique_endpoint() -> str:
    """生成唯一的 endpoint，避免 @st.cache_data 缓存冲突"""
    global _COUNTER
    _COUNTER += 1
    return f"/test_{_COUNTER}"


# ═══════════════════════════════════════
# fetch() 通用数据拉取
# ═══════════════════════════════════════

class TestFetch:
    """通用 fetch() 函数测试"""

    def test_success_returns_list(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", json=[{"id": 1, "name": "test"}])
            result = fetch(ep)
            assert len(result) == 1
            assert result[0]["name"] == "test"

    def test_http_error_returns_empty(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", status_code=500)
            result = fetch(ep)
            assert result == []

    def test_network_error_returns_empty(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", exc=requests.exceptions.ConnectionError)
            result = fetch(ep)
            assert result == []

    def test_timeout_returns_empty(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", exc=requests.exceptions.Timeout)
            result = fetch(ep)
            assert result == []

    def test_dict_response_wrapped_in_list(self):
        """API 返回 dict 时应被包装为 list"""
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", json={"key": "value"})
            result = fetch(ep)
            assert isinstance(result, list)
            assert len(result) == 1
            assert result[0]["key"] == "value"


# ═══════════════════════════════════════
# _check_api() 健康检查
# ═══════════════════════════════════════

class TestCheckApi:
    """健康检查函数测试"""

    def test_ok(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", json={"status": "ok"})
            ok, msg = _check_api()
            assert ok is True
            assert msg == ""

    def test_non_200_status(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", status_code=503, json={"detail": "unavailable"})
            ok, msg = _check_api()
            assert ok is False
            assert "503" in msg

    def test_connection_error(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", exc=requests.exceptions.ConnectionError)
            ok, msg = _check_api()
            assert ok is False
            assert "无法连接" in msg

    def test_timeout(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", exc=requests.exceptions.Timeout)
            ok, msg = _check_api()
            assert ok is False
            assert "超时" in msg


# ═══════════════════════════════════════
# fetch_kpi() KPI 数据
# ═══════════════════════════════════════

class TestFetchKpi:
    """KPI 数据获取测试

    注意：fetch_kpi() 无参，每次测试前必须清除缓存以避免串扰。
    """

    def setup_method(self):
        st.cache_data.clear()

    def test_success(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/dashboard/kpi",
                  json={"total_jobs": 9528, "city_count": 16, "company_count": 312, "avg_salary": 10.5})
            result = fetch_kpi()
            assert result["total_jobs"] == 9528
            assert result["city_count"] == 16
            assert result["avg_salary"] == 10.5

    def test_network_error_fallback(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/dashboard/kpi", exc=requests.exceptions.ConnectionError)
            result = fetch_kpi()
            assert result == {}

    def test_http_error_fallback(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/dashboard/kpi", status_code=500)
            result = fetch_kpi()
            assert result == {}
