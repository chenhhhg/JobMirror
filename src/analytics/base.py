"""分析模块抽象基类"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseAnalyzer(ABC):
    """所有分析模块必须继承此抽象类"""

    @property
    @abstractmethod
    def name(self) -> str:
        """模块唯一标识名，如 'city_salary'"""
        ...

    @abstractmethod
    def required_fields(self) -> List[str]:
        """返回此分析所需的数据字段列表"""
        ...

    @abstractmethod
    def output_schema(self) -> Dict[str, Any]:
        """返回输出数据结构的 JSON Schema 描述"""
        ...

    @abstractmethod
    def analyze(self, df: "pd.DataFrame", **params) -> Dict[str, Any]:
        """执行分析，返回可 JSON 序列化的结果"""
        ...
