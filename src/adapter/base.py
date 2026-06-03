from abc import ABC, abstractmethod
from typing import List, Any
from .models import StandardJob


class BaseAdapter(ABC):
    """适配器抽象基类，将各数据源原始数据转换为 StandardJob"""

    @abstractmethod
    def adapt(self, raw_data: Any) -> StandardJob:
        """将单条原始数据转换为 StandardJob"""
        ...

    def adapt_batch(self, raw_data_list: List[Any]) -> List[StandardJob]:
        """批量转换"""
        return [self.adapt(item) for item in raw_data_list]
