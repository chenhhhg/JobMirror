"""数据获取层测试：模拟 HTTP 请求，验证缓存和降级行为

注意：@st.cache_data 会缓存结果，带参数的函数使用唯一 endpoint 隔离，
无参函数 (health_check) 用 st.cache_data.clear() 隔离。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import requests
import requests_mock
import streamlit as st

from src.frontend.services.api_client import get, health_check, post

API = "http://localhost:8000"
_COUNTER = 0


def _unique_endpoint() -> str:
    global _COUNTER
    _COUNTER += 1
    return f"/test_{_COUNTER}"


# ═══════════════════════════════════════
# GET 请求
# ═══════════════════════════════════════

class TestGet:
    """api_client.get() 测试"""

    def test_success_returns_list(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", json=[{"id": 1, "name": "test"}])
            result = get(ep, ttl=0)
            assert len(result) == 1
            assert result[0]["name"] == "test"

    def test_success_returns_dict(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", json={"key": "value"})
            result = get(ep, ttl=0)
            assert result["key"] == "value"

    def test_http_error_returns_none(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", status_code=500)
            result = get(ep, ttl=0)
            assert result is None

    def test_network_error_returns_none(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", exc=requests.exceptions.ConnectionError)
            result = get(ep, ttl=0)
            assert result is None

    def test_timeout_returns_none(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", exc=requests.exceptions.Timeout)
            result = get(ep, ttl=0)
            assert result is None

    def test_with_params(self):
        ep = _unique_endpoint()
        with requests_mock.Mocker() as m:
            m.get(f"{API}{ep}", json=[{"param": "passed"}])
            result = get(ep, params={"limit": 10}, ttl=0)
            assert result is not None


# ═══════════════════════════════════════
# POST 请求
# ═══════════════════════════════════════

class TestPost:
    """api_client.post() 测试"""

    def test_success(self):
        with requests_mock.Mocker() as m:
            m.post(f"{API}/evaluate", json={"prediction": {"median": 15}})
            result = post("/evaluate", {"city": "北京"})
            assert result["prediction"]["median"] == 15

    def test_http_error_returns_none(self):
        with requests_mock.Mocker() as m:
            m.post(f"{API}/evaluate", status_code=500)
            result = post("/evaluate", {"city": "北京"})
            assert result is None

    def test_network_error_returns_none(self):
        with requests_mock.Mocker() as m:
            m.post(f"{API}/evaluate", exc=requests.exceptions.ConnectionError)
            result = post("/evaluate", {"city": "北京"})
            assert result is None


# ═══════════════════════════════════════
# 健康检查
# ═══════════════════════════════════════

class TestHealthCheck:
    """health_check() 测试"""

    def setup_method(self):
        st.cache_data.clear()

    def test_ok(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", json={"status": "ok"})
            ok, msg = health_check()
            assert ok is True
            assert msg == ""

    def test_non_200_status(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", status_code=503)
            ok, msg = health_check()
            assert ok is False
            assert "503" in msg

    def test_connection_error(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", exc=requests.exceptions.ConnectionError)
            ok, msg = health_check()
            assert ok is False
            assert "无法连接" in msg

    def test_timeout(self):
        with requests_mock.Mocker() as m:
            m.get(f"{API}/health", exc=requests.exceptions.Timeout)
            ok, msg = health_check()
            assert ok is False
            assert "超时" in msg
