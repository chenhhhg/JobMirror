"""爬虫运行脚本 — 三层架构调度层（Layer 2）

每 worker 线程独立 BrowserSession（Layer 1），调用 Fetcher（Layer 3）。
全局 TokenBucket 限速，所有 worker 共享。

用法:
  python scripts/run_crawler.py                         # 默认：爬 BOSS + 合并
  python scripts/run_crawler.py --source all             # 爬全部来源
  python scripts/run_crawler.py --workers 5              # 5 个城市并发
  python scripts/run_crawler.py --cities 北京 上海 深圳   # 仅指定城市
  python scripts/run_crawler.py --force                  # 强制重新爬取
  python scripts/run_crawler.py --no-randomize           # 关闭指纹随机化
  python scripts/run_crawler.py --threshold 0.5          # 降低自愈阈值
  python scripts/run_crawler.py --merge-only             # 仅合并已有碎片文件
  python scripts/run_crawler.py --no-merge               # 只爬不合并
  
示例：
  python run_crawler.py --source wuyou --workers 3
"""

import os
import sys
import json
import time
import queue
import random
import logging
import argparse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional, Callable

# 确保能找到 src 模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ═══════════════════════════════════════
# 全局配置
# ═══════════════════════════════════════

KEYWORDS = [
    "Python", "Java", "前端", "后端", "算法",
    "产品经理", "数据分析", "运维", "测试", "UI设计",
]

CITIES = [
    "北京", "上海", "广州", "深圳",
    "杭州", "成都", "武汉", "南京", "西安",
    "长沙", "天津", "重庆", "苏州", "郑州", "东莞",
]

RAW_BASE = os.path.join("data", "raw")     # data/raw/{source}/{city}/{keyword}.json
MERGED_DIR = os.path.join("data", "adapted")

# 自愈基线：每个关键词每页预期数据条数
# wuyou ≈ 25 条/页，zhipin ≈ 15 条/页，取保守值
EXPECTED_PER_PAGE = 20

# 自愈检查默认阈值：实际数据 / (pages × EXPECTED_PER_PAGE) < 此值则重爬
# 默认 0.75：需要至少 75% 的预期数据
DEFAULT_THRESHOLD = 0.75

# ── 反爬降速默认值（均可通过 CLI 覆盖）──
DEFAULT_RATE = 0.3          # 全局令牌桶速率（请求/秒），越小越慢
DEFAULT_BURST = 1           # 令牌桶突发容量
DEFAULT_KW_COOLDOWN = 12.0  # 关键词之间的基础冷却秒数（含随机抖动）
DEFAULT_REST_EVERY = 8      # 每爬 N 个关键词长休息一次（0=关闭）
DEFAULT_REST_SECS = 90.0    # 长休息秒数（含随机抖动）


# ═══════════════════════════════════════
# 日志系统 — 文件 + 队列（供 rich 消费）
# ═══════════════════════════════════════

class LogQueueHandler(logging.Handler):
    """将日志记录推送到线程安全队列，供主线程 rich 显示"""

    def __init__(self, log_queue: queue.Queue, level=logging.NOTSET):
        super().__init__(level)
        self.log_queue = log_queue

    def emit(self, record):
        try:
            msg = self.format(record)
            self.log_queue.put(("log", msg))
        except Exception:
            self.handleError(record)


def setup_file_logger(source: str) -> logging.Logger:
    """仅文件日志（全量 DEBUG），返回 logger 实例"""
    logger = logging.getLogger("crawler")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    log_dir = os.path.join("data", "logs")
    os.makedirs(log_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(log_dir, f"crawl_{source}_{timestamp}.log")

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(threadName)-10s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    logger.addHandler(fh)

    return logger


def add_queue_handler(logger: logging.Logger, q: queue.Queue, level: str = "INFO"):
    """给 logger 追加一个控制台队列 handler"""
    qh = LogQueueHandler(q)
    qh.setLevel(getattr(logging, level.upper(), logging.INFO))
    qh.setFormatter(logging.Formatter(
        "%(asctime)s | %(threadName)-10s | %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(qh)


# ═══════════════════════════════════════
# 文件 IO
# ═══════════════════════════════════════

def keyword_fragment_path(source: str, city: str, keyword: str) -> str:
    """返回碎片文件路径"""
    city_dir = os.path.join(RAW_BASE, source, _safe_filename(city))
    return os.path.join(city_dir, f"{_safe_filename(keyword)}.json")


def save_keyword_result(jobs: List[dict], source: str, city: str, keyword: str) -> str:
    """以城市/关键词为粒度保存原始数据 → data/raw/{source}/{city}/{keyword}.json"""
    filepath = keyword_fragment_path(source, city, keyword)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
    return filepath


def _safe_filename(s: str) -> str:
    unsafe = r'<>:"/\|?*'
    for c in unsafe:
        s = s.replace(c, "_")
    return s.strip().replace(" ", "_")


def load_all_fragments(source: str) -> List[dict]:
    """加载某个来源的所有碎片文件"""
    source_dir = os.path.join(RAW_BASE, source)
    if not os.path.isdir(source_dir):
        return []
    all_jobs = []
    for city_name in os.listdir(source_dir):
        city_dir = os.path.join(source_dir, city_name)
        if not os.path.isdir(city_dir):
            continue
        for fname in sorted(os.listdir(city_dir)):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(city_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    jobs = json.load(f)
                if isinstance(jobs, list):
                    all_jobs.extend(jobs)
            except Exception:
                pass
    return all_jobs


def should_re_crawl(frag_path: str, pages: int, threshold: float,
                    source: str, log) -> bool:
    """自愈检查：碎片文件数据量是否低于阈值

    实际记录数 / (pages × EXPECTED_PER_PAGE) < threshold 则需重爬

    Returns:
        True → 需要重爬，False → 跳过（数据充足）
    """
    if not os.path.isfile(frag_path):
        return True  # 不存在，需要爬

    try:
        with open(frag_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        log.info(f"🔧 HEAL | {source}/{os.path.basename(os.path.dirname(frag_path))}/"
                 f"{os.path.basename(frag_path).replace('.json', '')}  "
                 f"→ 文件损坏，重爬")
        return True

    if not isinstance(data, list):
        return True

    actual = len(data)
    expected = pages * EXPECTED_PER_PAGE
    ratio = actual / expected if expected > 0 else 0

    if ratio < threshold:
        log.info(f"🔧 HEAL | {source}/{os.path.basename(os.path.dirname(frag_path))}/"
                 f"{os.path.basename(frag_path).replace('.json', '')}  "
                 f"→ 数据不足 {actual}/{expected} ({ratio:.0%} < {threshold:.0%})，重爬")
        return True

    return False


def run_merge(source: str, console, file_logger=None, adapter=None) -> Optional[str]:
    """合并某个来源所有碎片文件，去重后输出 merged JSON"""
    if adapter is None:
        adapter = _get_adapter(source)
    if adapter is None:
        console.print(f"[red]未知来源: {source}[/]")
        return None

    printer = console.print

    printer(f"🔄 开始合并 [bold]{source}[/] 碎片文件...")
    if file_logger:
        file_logger.info(f"🔄 开始合并 {source} 碎片文件...")

    raw_jobs = load_all_fragments(source)
    if not raw_jobs:
        printer(f"[yellow]⚠ 没有找到 {source} 的碎片文件，跳过合并[/]")
        return None

    printer(f"  加载碎片: {len(raw_jobs)} 条原始数据")

    adapted = []
    failed = 0
    for item in raw_jobs:
        try:
            adapted.append(adapter.adapt(item))
        except Exception:
            failed += 1

    if failed:
        printer(f"  [dim]适配失败 {failed} 条[/]")

    seen = set()
    unique = []
    for j in adapted:
        key = (j.title, j.company, j.city, j.salary_raw)
        if key not in seen:
            seen.add(key)
            unique.append(j)

    printer(f"  适配成功: {len(adapted)}, 去重后: {len(unique)} 条")

    os.makedirs(MERGED_DIR, exist_ok=True)
    output_path = os.path.join(MERGED_DIR, f"{source}_adapted.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump([j.to_dict() for j in unique], f, ensure_ascii=False, indent=2)

    printer(f"[green]✅ 合并完成: {output_path} ({len(unique)} 条)[/]")
    return output_path


# 全局令牌桶限速器（所有 worker 共享）
_global_limiter = None


def get_limiter(rate_per_sec: float = DEFAULT_RATE, burst: int = DEFAULT_BURST):
    """获取全局令牌桶单例（首次调用时按传入参数初始化）"""
    global _global_limiter
    if _global_limiter is None:
        from src.crawler.utils import TokenBucket
        _global_limiter = TokenBucket(rate_per_sec=rate_per_sec, burst=burst)
    return _global_limiter


def _cooldown(log, crawled_count: int, kw_cooldown: float,
              rest_every: int, rest_secs: float) -> None:
    """关键词之间的降速停顿（含每 N 个关键词一次的长休息）

    在每个（非首个）关键词开爬前调用。crawled_count 为此前已爬关键词数。
    """
    if rest_every and rest_every > 0 and crawled_count % rest_every == 0:
        secs = rest_secs * random.uniform(0.9, 1.2)
        log.info(f"😴 REST | 已爬 {crawled_count} 个关键词 → 长休息 {secs:.0f}s")
        time.sleep(secs)
    elif kw_cooldown and kw_cooldown > 0:
        secs = kw_cooldown * random.uniform(0.8, 1.3)
        log.info(f"⏸️ COOL | 关键词间冷却 {secs:.0f}s")
        time.sleep(secs)


# ═══════════════════════════════════════
# 城市级爬虫工作函数
# ═══════════════════════════════════════

def crawl_city(source: str, city: str, keywords: List[str],
               pages: int, threshold: float,
               randomize: bool,
               progress_callback: Callable,
               kw_cooldown: float = DEFAULT_KW_COOLDOWN,
               rest_every: int = DEFAULT_REST_EVERY,
               rest_secs: float = DEFAULT_REST_SECS) -> dict:
    """单个城市所有关键词的爬取任务（跑在同一线程）

    每个 worker 线程内独立：
    1. 创建并启动 BrowserSession
    2. 创建对应 Fetcher（Layer 3）
    3. 逐关键词爬取 + 写入碎片文件
    4. 关闭 BrowserSession

    Returns:
        {keyword: count} 统计字典
    """
    from src.crawler.browser_session import BrowserSession
    from src.crawler.wuyou import WuyouFetcher
    from src.crawler.zhipin import ZhipinFetcher
    from src.adapter.wuyou_adapter import WuyouAdapter
    from src.adapter.zhipin_adapter import ZhipinAdapter

    log = logging.getLogger("crawler")

    # 创建线程内独立浏览器
    session = BrowserSession(
        randomize=randomize,
        logger=log,
    )

    try:
        session.start()
    except Exception as e:
        log.error(f"  ❌ 浏览器启动失败: {e}", exc_info=True)
        return {}

    # 创建 Fetcher + Adapter
    limiter = get_limiter()
    if source == "wuyou":
        fetcher = WuyouFetcher(session=session, limiter=limiter,
                               logger=log, randomize=randomize)
        adapter = WuyouAdapter()
    elif source == "zhipin":
        fetcher = ZhipinFetcher(session=session, limiter=limiter,
                                logger=log, randomize=randomize)
        adapter = ZhipinAdapter()
    else:
        session.close()
        return {}

    stats = {}
    crawled_count = 0  # 实际发起爬取的关键词数（用于降速节奏控制）
    try:
        for keyword in keywords:
            frag_path = keyword_fragment_path(source, city, keyword)
            if not should_re_crawl(frag_path, pages, threshold, source, log):
                progress_callback(0)
                continue

            # 降速：每个（非首个）关键词开爬前冷却 / 长休息
            if crawled_count > 0:
                _cooldown(log, crawled_count, kw_cooldown, rest_every, rest_secs)
            crawled_count += 1

            log.info(f"🚀 START | {source}/{city}/{keyword}  → 爬取 {pages} 页")
            try:
                raw_jobs = fetcher.crawl(keyword, city, max_pages=pages)
                if not raw_jobs:
                    log.info(f"⏹️ END  | {source}/{city}/{keyword}  → 无数据")
                    stats[keyword] = 0
                    progress_callback(0)
                    continue

                # 适配
                adapted = []
                for j in raw_jobs:
                    try:
                        adapted.append(adapter.adapt(j))
                    except Exception:
                        pass

                if not adapted:
                    log.info(f"⏹️ END  | {source}/{city}/{keyword}  → 适配后为空")
                    stats[keyword] = 0
                    progress_callback(0)
                    continue

                # 关键词级去重
                seen = set()
                unique = []
                for a in adapted:
                    key = (a.title, a.company, a.salary_raw)
                    if key not in seen:
                        seen.add(key)
                        unique.append(a)

                # 写碎片文件
                dict_list = [j.to_dict() for j in unique]
                save_keyword_result(dict_list, source, city, keyword)
                stats[keyword] = len(unique)
                log.info(f"✅ DONE | {source}/{city}/{keyword}  → {len(unique)} 条 → data/raw/{source}/{city}/{keyword}.json")
                progress_callback(len(unique))

            except Exception as e:
                log.error(f"❌ FAIL | {source}/{city}/{keyword}  → {e}")
                stats[keyword] = -1
                progress_callback(0)
                continue
    finally:
        session.close()

    return stats


# ═══════════════════════════════════════
# Rich 实时显示
# ═══════════════════════════════════════

def run_live_display(sources: List[str], cities_to_crawl: List[str],
                     keywords_to_crawl: List[str], args,
                     file_logger: logging.Logger) -> None:
    """用 rich Live 管理日志面板 + 进度条，驱动整个爬取流程"""
    from rich.console import Console
    from rich.live import Live
    from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn

    console = Console()
    log_queue: "queue.Queue" = queue.Queue()
    add_queue_handler(file_logger, log_queue, args.log_level)

    # 按 CLI 参数初始化全局令牌桶（必须在提交线程前完成）
    get_limiter(rate_per_sec=args.rate, burst=args.burst)

    log_source = "+".join(sources) if args.source == "all" else args.source

    # ── Rich 组件 ──
    progress = Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=None),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TextColumn("({task.completed}/{task.total})"),
        TimeElapsedColumn(),
        console=console,
        expand=True,
    )

    # 收集实际要爬的关键词（考虑 force + 自愈阈值）
    all_tasks = []  # [(source, city, keyword)]
    for source in sources:
        actual_kw = _resolve_keywords(source, keywords_to_crawl)
        for city in cities_to_crawl:
            for kw in actual_kw:
                frag_path = keyword_fragment_path(source, city, kw)
                if args.force or should_re_crawl(frag_path, args.pages, args.threshold, source, file_logger):
                    all_tasks.append((source, city, kw))

    if not all_tasks:
        console.print("[green]✅ 所有碎片文件数据量充足，跳过爬取[/]")
    else:
        task_id = progress.add_task(
            f"[cyan]{log_source} 爬取进度",
            total=len(all_tasks),
        )

    # 日志缓存（保留最近 50 行）
    MAX_LOG_LINES = 50
    log_lines: List[str] = []

    def make_callback(_src, _city):
        def cb(_count):
            log_queue.put(("progress",))
        return cb

    with Live(
        console=console,
        refresh_per_second=4,
        screen=True,
    ) as live:
        # 初始渲染：显示启动日志
        log_lines.append("🟢 爬虫系统启动中...")
        log_lines.append(f"  来源: {log_source} | 并发: {args.workers} | 页数: {args.pages}")
        live.update(_build_layout(log_lines, progress, log_source))

        if all_tasks:
            with ThreadPoolExecutor(max_workers=args.workers,
                                    thread_name_prefix="city") as executor:
                source_groups = {}
                for src, city, kw in all_tasks:
                    source_groups.setdefault((src, city), []).append(kw)

                future_map = {}
                for (src, city), kws in source_groups.items():
                    actual_pages = _resolve_source_pages(src, args)
                    future = executor.submit(
                        crawl_city, src, city, kws,
                        actual_pages, args.threshold,
                        not args.no_randomize,
                        make_callback(src, city),
                        args.kw_cooldown, args.rest_every, args.rest_secs,
                    )
                    future_map[future] = (src, city)

                done_futures = set()
                while len(done_futures) < len(future_map):
                    # 消费日志队列
                    queue_drained = False
                    while not queue_drained:
                        try:
                            item = log_queue.get(timeout=0.2)
                            if item[0] == "log":
                                log_lines.append(item[1])
                                if len(log_lines) > MAX_LOG_LINES:
                                    log_lines = log_lines[-MAX_LOG_LINES:]
                            elif item[0] == "progress":
                                progress.update(task_id, advance=1)
                        except queue.Empty:
                            queue_drained = True

                    # 检查已完成的任务
                    for future in list(future_map.keys()):
                        if future not in done_futures and future.done():
                            done_futures.add(future)

                    live.update(_build_layout(log_lines, progress, log_source))

                # 最后一次清空队列
                while True:
                    try:
                        item = log_queue.get_nowait()
                        if item[0] == "log":
                            log_lines.append(item[1])
                            if len(log_lines) > MAX_LOG_LINES:
                                log_lines = log_lines[-MAX_LOG_LINES:]
                        elif item[0] == "progress":
                            progress.update(task_id, advance=1)
                    except queue.Empty:
                        break

                live.update(_build_layout(log_lines, progress, log_source))

    # ── 阶段二：合并 ──
    if not args.no_merge and all_tasks:
        console.print("\n[bold]阶段二：合并碎片文件[/]")
        for source in sources:
            run_merge(source, console, file_logger)

    # 打印最后几行日志
    console.print("\n[dim]─ 最后日志 ─[/]")
    for line in log_lines[-5:]:
        console.print(line)
    console.print(f"\n[dim]完整日志流: data/logs/[/]")


def _build_layout(log_lines, progress, title):
    """组装 rich Layout：上方日志面板 + 下方进度条"""
    from rich.layout import Layout
    from rich.panel import Panel

    log_text = "\n".join(log_lines[-25:]) if log_lines else "[dim]等待日志...[/]"
    log_panel = Panel(
        log_text,
        title=f"[bold]{title}[/]",
        border_style="blue",
        height=20,
        padding=(1, 2),
    )
    layout = Layout()
    layout.split_column(
        Layout(log_panel, name="log"),
        Layout(progress, name="progress", size=4),
    )
    return layout


# ═══════════════════════════════════════
# 参数辅助
# ═══════════════════════════════════════

def _resolve_keywords(source, keywords_to_crawl):
    """按来源返回实际关键词列表"""
    if source == "zhipin":
        return keywords_to_crawl[:5] if len(keywords_to_crawl) > 5 else keywords_to_crawl
    return keywords_to_crawl


def _resolve_source_pages(source, args):
    """按来源返回实际页数"""
    if source == "zhipin":
        return min(args.pages, 2)
    return args.pages


# ═══════════════════════════════════════
# CLI
# ═══════════════════════════════════════

def parse_args():
    parser = argparse.ArgumentParser(
        description="职镜 - 数据采集系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  %(prog)s                              # 默认：爬 BOSS + 合并\n"
            "  %(prog)s --source all                 # 爬全部来源\n"
            "  %(prog)s --source wuyou --workers 5   # 爬前程无忧，5并发\n"
            "  %(prog)s --cities 北京 上海 深圳       # 仅指定城市\n"
            "  %(prog)s --rate 0.15 --kw-cooldown 20 # 更慢更稳（反爬）\n"
            "  %(prog)s --rest-every 5 --rest-secs 180  # 每5个关键词歇3分钟\n"
            "  %(prog)s --rest-every 0               # 关闭长休息\n"
            "  %(prog)s --no-randomize               # 关闭指纹随机化\n"
            "  %(prog)s --force                      # 强制重新爬取\n"
            "  %(prog)s --threshold 0.5              # 降低自愈阈值\n"
            "  %(prog)s --merge-only                 # 仅合并已有碎片\n"
        ),
    )
    parser.add_argument("--source", choices=["wuyou", "zhipin", "all"],
                        default="zhipin",
                        help="爬虫来源 (默认: zhipin)")
    parser.add_argument("--workers", type=int, default=3, choices=range(1, 6),
                        help="城市级并发数 (1-5, 默认 3)")
    parser.add_argument("--cities", nargs="*", help="指定城市列表")
    parser.add_argument("--keywords", nargs="*", help="指定关键词列表")
    parser.add_argument("--pages", type=int, default=5,
                        help="每个关键词每城市爬取页数 (默认 5)")
    # ── 反爬降速参数 ──
    parser.add_argument("--rate", type=float, default=DEFAULT_RATE,
                        help=f"全局令牌桶速率（请求/秒），越小越慢 "
                             f"(默认 {DEFAULT_RATE}，约每 {1/DEFAULT_RATE:.1f}s 一个请求)")
    parser.add_argument("--burst", type=int, default=DEFAULT_BURST,
                        help=f"令牌桶突发容量 (默认 {DEFAULT_BURST})")
    parser.add_argument("--kw-cooldown", type=float, default=DEFAULT_KW_COOLDOWN,
                        dest="kw_cooldown",
                        help=f"关键词之间的基础冷却秒数，含随机抖动 "
                             f"(默认 {DEFAULT_KW_COOLDOWN})")
    parser.add_argument("--rest-every", type=int, default=DEFAULT_REST_EVERY,
                        dest="rest_every",
                        help=f"每爬 N 个关键词长休息一次，0=关闭 "
                             f"(默认 {DEFAULT_REST_EVERY})")
    parser.add_argument("--rest-secs", type=float, default=DEFAULT_REST_SECS,
                        dest="rest_secs",
                        help=f"长休息秒数，含随机抖动 (默认 {DEFAULT_REST_SECS})")
    parser.add_argument("--no-randomize", action="store_true",
                        help="关闭 UA/Viewport/Locale 等指纹随机化")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD,
                        help=f"自愈阈值 0~1.0 (默认 {DEFAULT_THRESHOLD})，"
                             f"实际数据量 / (页数×{EXPECTED_PER_PAGE}) 低于此值则自动重爬")
    parser.add_argument("--force", action="store_true",
                        help="强制重新爬取（跳过所有检查，覆盖已有碎片）")
    parser.add_argument("--no-merge", action="store_true",
                        help="爬取后不合并碎片文件")
    parser.add_argument("--merge-only", action="store_true",
                        help="仅合并已有碎片文件，不爬取")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING"],
                        help="控制台日志级别 (默认 INFO)")
    return parser.parse_args()


def main():
    args = parse_args()
    sources = ["wuyou", "zhipin"] if args.source == "all" else [args.source]
    cities_to_crawl = args.cities or CITIES
    keywords_to_crawl = args.keywords or KEYWORDS

    log_source = "+".join(sources) if args.source == "all" else args.source
    file_logger = setup_file_logger(log_source)
    file_logger.info("职镜 - 数据采集系统")
    file_logger.info(f"来源: {args.source} | 并发: {args.workers} | 页数: {args.pages} | "
                     f"阈值: {args.threshold} | "
                     f"随机化: {'开' if not args.no_randomize else '关'}")
    file_logger.info(f"降速: 速率 {args.rate} 请求/s | 关键词冷却 {args.kw_cooldown}s | "
                     f"每 {args.rest_every} 个长休息 {args.rest_secs}s")
    if args.force:
        file_logger.info("🔧 强制模式已启用，跳过自愈检查")

    # ── 仅合并模式 ──
    if args.merge_only:
        from rich.console import Console
        console = Console()
        for source in sources:
            run_merge(source, console, file_logger)
        console.print("[green]合并完成[/]")
        return

    # ── 爬取 + 合并 ──
    run_live_display(sources, cities_to_crawl, keywords_to_crawl, args, file_logger)


def _get_adapter(source: str):
    if source == "wuyou":
        from src.adapter.wuyou_adapter import WuyouAdapter
        return WuyouAdapter()
    elif source == "zhipin":
        from src.adapter.zhipin_adapter import ZhipinAdapter
        return ZhipinAdapter()
    return None


if __name__ == "__main__":
    main()
