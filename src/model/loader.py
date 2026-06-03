"""模型加载器：服务启动时从 pickle 加载模型和预处理器"""

import pickle
import os
from typing import Optional


class ModelLoader:
    """模型与预处理器加载器"""

    def __init__(self, model_dir: str = "data/models"):
        self.model_dir = model_dir
        self._model: Optional[object] = None
        self._preprocessor: Optional[object] = None
        self._loaded = False

    @property
    def model_path(self) -> str:
        return os.path.join(self.model_dir, "xgboost.pkl")

    @property
    def preprocessor_path(self) -> str:
        return os.path.join(self.model_dir, "preprocessor.pkl")

    def load(self) -> bool:
        """加载模型和预处理器，返回是否成功"""
        if self._loaded:
            return True

        if not os.path.exists(self.model_path):
            print(f"  ⚠ 模型文件不存在: {self.model_path}")
            return False

        try:
            with open(self.model_path, "rb") as f:
                self._model = pickle.load(f)
            with open(self.preprocessor_path, "rb") as f:
                self._preprocessor = pickle.load(f)
            self._loaded = True
            print(f"  ✅ 模型已加载: {self.model_path}")
            return True
        except Exception as e:
            print(f"  ❌ 模型加载失败: {e}")
            return False

    @property
    def model(self) -> object:
        if not self._loaded and not self.load():
            raise RuntimeError("模型未加载")
        return self._model

    @property
    def preprocessor(self) -> object:
        if not self._loaded and not self.load():
            raise RuntimeError("预处理器未加载")
        return self._preprocessor

    @property
    def is_loaded(self) -> bool:
        return self._loaded


# 全局单例
_model_loader = ModelLoader()


def get_model_loader() -> ModelLoader:
    return _model_loader
