"""启动脚本：同时启动 FastAPI 后端 和 Streamlit 前端"""

import os
import sys
import subprocess
import time
import signal
import atexit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def start_api():
    """启动 FastAPI 后端"""
    env = os.environ.copy()
    env["PYTHONPATH"] = ROOT
    proc = subprocess.Popen(
        ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return proc


def start_frontend():
    """启动 Streamlit 前端"""
    env = os.environ.copy()
    env["PYTHONPATH"] = ROOT
    proc = subprocess.Popen(
        ["streamlit", "run", "src/frontend/app.py",
         "--server.port", "8501",
         "--server.address", "0.0.0.0",
         "--browser.serverAddress", "localhost",
         "--server.headless", "true"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return proc


def main():
    print("=" * 60)
    print("  职镜 - 启动中")
    print("=" * 60)

    # 启动 API
    print("\n[1/2] 启动 FastAPI 后端 (port 8000)...")
    api_proc = start_api()
    time.sleep(3)
    if api_proc.poll() is not None:
        print(f"  ❌ API 启动失败")
        sys.exit(1)
    print("  ✅ API 已启动: http://localhost:8000")

    # 启动前端
    print("\n[2/2] 启动 Streamlit 前端 (port 8501)...")
    frontend_proc = start_frontend()
    time.sleep(5)
    if frontend_proc.poll() is not None:
        print(f"  ❌ 前端启动失败")
        sys.exit(1)
    print("  ✅ 前端已启动: http://localhost:8501")

    print("\n" + "=" * 60)
    print("  职镜运行中")
    print(f"  API:      http://localhost:8000")
    print(f"  API文档:  http://localhost:8000/docs")
    print(f"  前端:     http://localhost:8501")
    print("  Ctrl+C 停止所有服务")
    print("=" * 60)

    # 等待任一进程退出
    try:
        while True:
            time.sleep(1)
            if api_proc.poll() is not None:
                print("⚠ API 进程已退出")
                break
            if frontend_proc.poll() is not None:
                print("⚠ 前端进程已退出")
                break
    except KeyboardInterrupt:
        print("\n正在停止服务...")
    finally:
        api_proc.terminate()
        frontend_proc.terminate()
        api_proc.wait()
        frontend_proc.wait()
        print("服务已停止")


if __name__ == "__main__":
    main()
