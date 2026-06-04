"""统一 API 客户端

替代各页面中重复的 requests 样板代码，集中处理：
- GET/POST 请求
- st.cache_data 缓存
- 超时、异常降级
- 健康检查
"""

from typing import Union, Optional
import requests
import streamlit as st

API = "http://localhost:8000"


def get(endpoint: str, params: Optional[dict] = None, ttl: int = 60) -> Union[dict, list, None]:
    """带缓存的 GET 请求

    参数:
        endpoint: API 路径（如 /dashboard/kpi）
        params: URL 查询参数（可选）
        ttl: 缓存时间（秒），dashboard 数据用 60，稳定数据用 300

    返回:
        JSON 解析后的 dict 或 list，异常时返回 None
    """
    full_url = f"{API}{endpoint}"

    @st.cache_data(ttl=ttl, show_spinner="加载数据中...")
    def _get(url: str, _params_str: str):
        try:
            r = requests.get(url, params=params, timeout=10)
            return r.json() if r.status_code == 200 else None
        except requests.ConnectionError:
            return None
        except requests.Timeout:
            return None
        except Exception:
            return None

    return _get(full_url, str(params))


def post(endpoint: str, json_data: dict, timeout: int = 15) -> Optional[dict]:
    """POST 请求（不缓存）

    参数:
        endpoint: API 路径（如 /evaluate）
        json_data: 请求体
        timeout: 超时时间（秒）

    返回:
        JSON 解析后的 dict，异常时返回 None
    """
    try:
        r = requests.post(f"{API}{endpoint}", json=json_data, timeout=timeout)
        return r.json() if r.status_code == 200 else None
    except requests.ConnectionError:
        return None
    except requests.Timeout:
        return None
    except Exception:
        return None


def health_check() -> tuple[bool, str]:
    """检查后端 API 是否可达

    返回:
        (ok: bool, msg: str)
    """
    try:
        r = requests.get(f"{API}/health", timeout=3)
        if r.status_code == 200:
            return True, ""
        return False, f"API 返回状态码 {r.status_code}"
    except requests.ConnectionError:
        return False, f"无法连接到 API（{API}），请确认后端已启动"
    except requests.Timeout:
        return False, "API 连接超时"
    except Exception as e:
        return False, str(e)
