"""分析模块注册中心：自动扫描并注册所有 BaseAnalyzer 子类"""

import inspect
import pkgutil
import importlib
from typing import Dict, List, Type

from .base import BaseAnalyzer


class AnalyzerRegistry:
    """分析模块注册中心

    启动时自动扫描 analytics 包，发现并注册所有 BaseAnalyzer 子类。
    API 层通过注册中心动态路由 /analysis/{module_name}。
    """

    _analyzers: Dict[str, BaseAnalyzer] = {}

    @classmethod
    def discover(cls, package_name: str = "src.analytics") -> Dict[str, BaseAnalyzer]:
        """扫描包中所有 BaseAnalyzer 子类并实例化注册"""
        cls._analyzers.clear()

        try:
            package = importlib.import_module(package_name)
        except ImportError:
            package = importlib.import_module("analytics")

        package_path = getattr(package, "__path__", [])

        for importer, modname, ispkg in pkgutil.iter_modules(package_path):
            if modname in ("base", "registry", "__init__"):
                continue
            try:
                full_name = f"{package_name}.{modname}"
                module = importlib.import_module(full_name)
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if (issubclass(obj, BaseAnalyzer) and obj is not BaseAnalyzer
                            and not inspect.isabstract(obj)):
                        instance = obj()
                        cls._analyzers[instance.name] = instance
                        print(f"  📦 注册分析模块: {instance.name}")
            except Exception as e:
                print(f"  ⚠ 扫描模块 {modname} 失败: {e}")

        return cls._analyzers

    @classmethod
    def get(cls, name: str) -> BaseAnalyzer:
        """按名称获取分析模块"""
        if name not in cls._analyzers:
            raise KeyError(f"分析模块 '{name}' 未注册")
        return cls._analyzers[name]

    @classmethod
    def list_modules(cls) -> List[dict]:
        """返回所有已注册模块的元数据列表"""
        modules = []
        for name, instance in cls._analyzers.items():
            modules.append({
                "name": name,
                "required_fields": instance.required_fields(),
                "output_schema": instance.output_schema(),
            })
        return modules

    @classmethod
    def get_all(cls) -> Dict[str, BaseAnalyzer]:
        return dict(cls._analyzers)
