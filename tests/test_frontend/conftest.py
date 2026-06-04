"""前端测试共享 fixture"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pytest


@pytest.fixture
def mock_health_ok():
    """模拟健康检查通过的 requests_mock"""
    import requests_mock
    with requests_mock.Mocker() as m:
        m.get("http://localhost:8000/health", json={"status": "ok"})
        yield m
