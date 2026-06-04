#!/usr/bin/env python3
"""一键运行所有测试并生成测试报告

用法：
    python tools/test_report.py                          # 全部测试
    python tools/test_report.py --frontend-only          # 仅前端测试
    python tools/test_report.py --verbose                # 详细输出
    python tools/test_report.py --coverage               # 带覆盖率（需 pytest-cov）
    python tools/test_report.py --output report.txt      # 输出到文件
"""

import sys
import os
import subprocess
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ARGS = ["--tb=short", "-q"]
MODULES = {
    "全部测试": "tests/",
    "前端图表组件": "tests/test_frontend/test_charts.py",
    "前端数据获取": "tests/test_frontend/test_fetchers.py",
    "前端测试 (合计)": "tests/test_frontend/",
    "API 层": "tests/test_api.py",
    "清洗层": "tests/test_cleaning.py",
    "模型层": "tests/test_model.py",
    "适配层": "tests/test_adapter.py",
    "分析层": "tests/test_analytics.py",
    "存储层": "tests/test_storage.py",
    "爬虫层": "tests/test_crawler.py",
}


def run_test(target: str, verbose: bool = False, coverage: bool = False) -> dict:
    """运行单个测试模块，返回统计结果"""
    cmd = [sys.executable, "-m", "pytest"]
    if coverage:
        cmd.extend(["--cov=src", "--cov-report=term-missing"])
    if not verbose:
        cmd.extend(DEFAULT_ARGS)
    else:
        cmd.append("-v")
    cmd.append(target)

    start = time.time()
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    elapsed = time.time() - start

    # 解析 pytest 输出
    stdout = result.stdout
    stderr = result.stderr

    # 统计
    passed = failed = errors = skipped = 0
    for line in stdout.splitlines():
        if "passed" in line and "failed" in line:
            # "3 passed, 1 failed in 0.50s"
            parts = line.split()
            for i, p in enumerate(parts):
                if p == "passed":
                    passed = int(parts[i - 1])
                elif p == "failed":
                    failed = int(parts[i - 1])
                elif p == "errors" and parts[i - 1].isdigit():
                    errors = int(parts[i - 1])
                elif p in ("skipped", "xfailed"):
                    skipped = int(parts[i - 1])
        elif "passed" in line and "=" not in line:
            # "1 passed"
            for p in line.split():
                if p.lstrip("-").isdigit():
                    passed = int(p)
        elif "failed" in line and "=" not in line and "failed" not in stdout.splitlines()[-3:]:
            pass

    # 用 summary 行精确解析
    for line in stdout.splitlines():
        line = line.strip()
        if "passed" in line and ("failed" in line or "error" in line):
            import re
            m = re.search(r"(\d+)\s+passed", line)
            if m:
                passed = int(m.group(1))
            m = re.search(r"(\d+)\s+failed", line)
            if m:
                failed = int(m.group(1))
            m = re.search(r"(\d+)\s+errors?", line)
            if m:
                errors = int(m.group(1))
            break

    total = passed + failed + errors + skipped
    status = "✅" if failed == 0 and errors == 0 else "❌"

    return {
        "name": target,
        "status": status,
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "elapsed": f"{elapsed:.2f}s",
        "stdout": stdout,
        "stderr": stderr,
        "returncode": result.returncode,
    }


def print_report(results: list, elapsed_total: float, verbose: bool = False):
    """打印格式化的测试报告"""
    sep = "=" * 68

    print(f"\n{sep}")
    print(f"  职镜 测试报告")
    print(f"  运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Python:   {sys.version.split()[0]}")
    print(f"  工作目录: {ROOT}")
    print(sep)

    # 模块结果表
    header = f"{'模块':<20} {'状态':<6} {'总数':>6} {'通过':>6} {'失败':>6} {'错误':>6} {'耗时':>8}"
    print(f"\n{header}")
    print("-" * len(header))
    total_passed = total_failed = total_errors = total_all = 0
    for r in results:
        print(
            f"{r['name']:<20} {r['status']:<6} "
            f"{r['total']:>6} {r['passed']:>6} {r['failed']:>6} {r['errors']:>6} {r['elapsed']:>8}"
        )
        total_passed += r["passed"]
        total_failed += r["failed"]
        total_errors += r["errors"]
        total_all += r["total"]
    print("-" * len(header))
    total_status = "✅" if total_failed == 0 and total_errors == 0 else "❌"
    print(f"{'合计':<20} {total_status:<6} {total_all:>6} {total_passed:>6} {total_failed:>6} {total_errors:>6} {elapsed_total:>8.2f}s")

    # 失败详情
    failed_modules = [r for r in results if r["failed"] > 0 or r["errors"] > 0]
    if failed_modules:
        print(f"\n{sep}")
        print("  ❌ 失败详情")
        print(sep)
        for r in failed_modules:
            print(f"\n  📁 {r['name']} ({r['failed']} failed, {r['errors']} errors)")
            # 提取 FAILED 行
            for line in r["stdout"].splitlines():
                if "FAILED" in line:
                    print(f"    {line.strip()}")
            # 提取错误 traceback
            in_error = False
            for line in r["stderr"].splitlines():
                if "Error" in line or "Traceback" in line:
                    in_error = True
                if in_error:
                    print(f"    {line.strip()}")
                    if line.strip() == "":
                        in_error = False

    # 失败率统计
    if total_all > 0:
        fail_rate = (total_failed + total_errors) / total_all * 100
        print(f"\n  📊 通过率: {total_passed / total_all * 100:.1f}%  ({total_passed}/{total_all})")
        print(f"  ⚠️  失败率: {fail_rate:.1f}%")

    print(f"\n{sep}")
    if total_failed == 0 and total_errors == 0:
        print("  🎉 全部测试通过!")
    else:
        print(f"  ⚠️  {total_failed} 个失败, {total_errors} 个错误")
    print(sep)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="职镜一键测试报告工具")
    parser.add_argument("--frontend-only", action="store_true", help="仅运行前端测试")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--coverage", action="store_true", help="带覆盖率报告")
    parser.add_argument("--output", "-o", type=str, help="输出到文件")
    args = parser.parse_args()

    if args.frontend_only:
        targets = {
            "前端图表组件": "tests/test_frontend/test_charts.py",
            "前端数据获取": "tests/test_frontend/test_fetchers.py",
        }
    else:
        targets = MODULES

    print(f"\n  职镜 测试运行中... ({len(targets)} 个模块)\n")

    results = []
    start_total = time.time()
    for name, target in targets.items():
        print(f"  ▶  {name}...", end="", flush=True)
        r = run_test(target, verbose=args.verbose, coverage=args.coverage)
        print(f" {r['status']}  ({r['elapsed']})")
        r["name"] = name
        results.append(r)

    elapsed_total = time.time() - start_total

    # 输出
    import io
    old_stdout = sys.stdout

    if args.output:
        buf = io.StringIO()
        sys.stdout = buf

    print_report(results, elapsed_total, verbose=args.verbose)

    if args.output:
        sys.stdout = old_stdout
        output_path = os.path.join(ROOT, args.output)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(buf.getvalue())
        print(f"\n  报告已写入: {output_path}")
    else:
        # 直接用列表推导收集所有结果字符串来保持兼容
        pass

    # 返回码
    total_failed = sum(r["failed"] for r in results)
    total_errors = sum(r["errors"] for r in results)
    sys.exit(0 if total_failed == 0 and total_errors == 0 else 1)


if __name__ == "__main__":
    main()
