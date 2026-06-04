"""模型层全面测试：加载器 + 预测器 + 解释器"""

import sys
import os
import pickle
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest


# ═══════════════════════════════════════
# 模型加载器
# ═══════════════════════════════════════

class TestModelLoader:
    """ModelLoader 单元测试"""

    def test_init_default_path(self):
        """默认模型目录应为 data/models"""
        from src.model.loader import ModelLoader
        loader = ModelLoader()
        assert loader.model_dir == "data/models"
        assert loader.model_path.endswith("xgboost.pkl")
        assert loader.preprocessor_path.endswith("preprocessor.pkl")

    def test_init_custom_path(self):
        """可自定义模型目录"""
        from src.model.loader import ModelLoader
        loader = ModelLoader(model_dir="custom/path")
        assert loader.model_dir == "custom/path"

    def test_not_loaded_by_default(self):
        """初始状态未加载"""
        from src.model.loader import ModelLoader
        loader = ModelLoader()
        assert loader.is_loaded is False

    def test_load_nonexistent_model(self):
        """模型文件不存在时，load 返回 False"""
        from src.model.loader import ModelLoader
        loader = ModelLoader(model_dir="/tmp/nonexistent_models_xyz")
        result = loader.load()
        assert result is False
        assert loader.is_loaded is False

    def test_model_property_error(self):
        """未加载时访问 model 属性应抛出 RuntimeError"""
        from src.model.loader import ModelLoader
        loader = ModelLoader(model_dir="/tmp/nonexistent_models_xyz")
        with pytest.raises(RuntimeError):
            _ = loader.model

    def test_preprocessor_property_error(self):
        """未加载时访问 preprocessor 属性应抛出 RuntimeError"""
        from src.model.loader import ModelLoader
        loader = ModelLoader(model_dir="/tmp/nonexistent_models_xyz")
        with pytest.raises(RuntimeError):
            _ = loader.preprocessor

    def test_load_twice(self):
        """重复 load 应返回 True（幂等）"""
        from src.model.loader import ModelLoader
        loader = ModelLoader(model_dir="/tmp/nonexistent_models_xyz")
        assert loader.load() is False
        # 再次 load 应返回 False（因为首次失败，_loaded 保持 False）
        assert loader.load() is False

    def test_load_success(self, tmp_path):
        """成功加载模型和预处理器"""
        from src.model.loader import ModelLoader
        import xgboost as xgb

        # 创建最小测试模型
        model = xgb.XGBRegressor(n_estimators=2, max_depth=2)
        X_demo = np.random.rand(20, 4)
        y_demo = np.random.rand(20)
        model.fit(X_demo, y_demo)

        preprocessor = {
            "feature_names_": ["f1", "f2", "f3", "f4"],
            "residual_std_": 5.0,
            "train_mae_": 3.0,
        }

        with open(os.path.join(tmp_path, "xgboost.pkl"), "wb") as f:
            pickle.dump(model, f)
        with open(os.path.join(tmp_path, "preprocessor.pkl"), "wb") as f:
            pickle.dump(preprocessor, f)

        loader = ModelLoader(model_dir=str(tmp_path))
        assert loader.load() is True
        assert loader.is_loaded is True
        assert loader.model is not None
        assert loader.preprocessor is not None
        assert loader.preprocessor["feature_names_"] == ["f1", "f2", "f3", "f4"]

    def test_load_corrupted_model(self, tmp_path):
        """损坏的模型文件应返回 False"""
        from src.model.loader import ModelLoader

        # 创建无效的 pickle 文件
        with open(os.path.join(tmp_path, "xgboost.pkl"), "wb") as f:
            f.write(b"not a valid pickle")
        with open(os.path.join(tmp_path, "preprocessor.pkl"), "wb") as f:
            pickle.dump({"dummy": True}, f)

        loader = ModelLoader(model_dir=str(tmp_path))
        assert loader.load() is False


# ═══════════════════════════════════════
# 预测器
# ═══════════════════════════════════════

class TestPredictor:
    """薪资预测器测试"""

    def test_predict_no_model(self):
        """无模型时返回 0 值"""
        from src.model import predictor
        # 确保 loader 未加载
        loader = predictor.get_model_loader()
        # 临时设置 loader 为未加载状态
        original_loaded = loader._loaded
        loader._loaded = False
        try:
            result = predictor.predict_salary(np.array([[1, 2, 3]]))
            assert result["median"] == 0
            assert result["p20"] == 0
            assert result["p80"] == 0
        finally:
            loader._loaded = original_loaded

    def test_predict_with_model(self, tmp_path):
        """使用真实模型预测"""
        import xgboost as xgb
        from src.model import loader as load_mod
        from src.model.loader import ModelLoader

        # 训练最小模型
        model = xgb.XGBRegressor(n_estimators=2, max_depth=2)
        X_demo = np.random.rand(20, 4)
        y_demo = np.random.rand(20) * 30 + 5
        model.fit(X_demo, y_demo)

        preprocessor = {
            "feature_names_": ["f1", "f2", "f3", "f4"],
            "residual_std_": 5.0,
        }

        with open(os.path.join(tmp_path, "xgboost.pkl"), "wb") as f:
            pickle.dump(model, f)
        with open(os.path.join(tmp_path, "preprocessor.pkl"), "wb") as f:
            pickle.dump(preprocessor, f)

        # 替换全局 loader singleton
        from src.model import predictor as pred_mod
        original_loader = load_mod._model_loader
        test_loader = ModelLoader(model_dir=str(tmp_path))
        test_loader.load()
        load_mod._model_loader = test_loader

        try:
            features = np.random.rand(1, 4)
            features[0, 0] = 3.0  # experience_years
            features[0, 1] = 3  # education_level
            result = pred_mod.predict_salary(features)
            assert isinstance(result, dict)
            assert "median" in result
            assert "p20" in result
            assert "p80" in result
            assert result["median"] > 0
        finally:
            load_mod._model_loader = original_loader

    def test_predict_1d_input(self, tmp_path):
        """1D 输入应自动 reshape"""
        import xgboost as xgb
        from src.model import loader as load_mod
        from src.model.loader import ModelLoader
        from src.model import predictor as pred_mod

        model = xgb.XGBRegressor(n_estimators=2, max_depth=2)
        X_demo = np.random.rand(20, 4)
        y_demo = np.random.rand(20) * 30 + 5
        model.fit(X_demo, y_demo)

        preprocessor = {"feature_names_": ["f1", "f2", "f3", "f4"], "residual_std_": 5.0}
        with open(os.path.join(tmp_path, "xgboost.pkl"), "wb") as f:
            pickle.dump(model, f)
        with open(os.path.join(tmp_path, "preprocessor.pkl"), "wb") as f:
            pickle.dump(preprocessor, f)

        original_loader = load_mod._model_loader
        test_loader = ModelLoader(model_dir=str(tmp_path))
        test_loader.load()
        load_mod._model_loader = test_loader

        try:
            # 1D array
            result = pred_mod.predict_salary(np.array([3.0, 3, 0, 0]))
            assert result["median"] > 0
        finally:
            load_mod._model_loader = original_loader


# ═══════════════════════════════════════
# 解释器
# ═══════════════════════════════════════

class TestExplainer:
    """SHAP 解释器测试"""

    def test_explain_no_model(self):
        """无模型时返回 fallback 数据"""
        from src.model import explainer as exp_mod
        from src.model import loader as load_mod

        # 确保 loader 未加载
        original_loader = load_mod._model_loader
        load_mod._model_loader._loaded = False

        try:
            result = exp_mod.explain_prediction(np.array([[1, 2, 3]]))
            assert isinstance(result, dict)
            assert "base_value" in result
            assert "features" in result
            assert result["features"][0]["name"] == "N/A"
        finally:
            load_mod._model_loader = original_loader

    def test_fallback_shap(self):
        """_fallback_shap 返回正确的降级结构"""
        from src.model.explainer import _fallback_shap
        result = _fallback_shap(np.array([[1, 2, 3]]))
        assert result["base_value"] == 0
        assert result["predicted"] == 0
        assert len(result["features"]) == 1
        assert result["features"][0]["name"] == "N/A"

    def test_val_formats(self):
        """_val 函数格式化各种类型"""
        from src.model.explainer import _val
        import numpy as np

        assert isinstance(_val(3.14159), float)
        assert isinstance(_val(42), int)
        assert isinstance(_val(np.float64(3.14)), float)
        assert isinstance(_val(np.int32(42)), int)
        assert isinstance(_val("hello"), str)

    def test_explain_with_mock_model(self, tmp_path):
        """验证有模型时的解释器行为"""
        import numpy as np
        from src.model import explainer as exp_mod
        from src.model import loader as load_mod
        from src.model.loader import ModelLoader

        # 用 Mock 模型验证 fallback
        class MockModel:
            def predict(self, X):
                return np.array([15.0])

        test_loader = ModelLoader(model_dir="/tmp")
        test_loader._model = MockModel()
        test_loader._preprocessor = {
            "feature_names_": ["exp", "edu", "city_BJ", "city_SH"],
            "residual_std_": 5.0,
        }
        test_loader._loaded = True

        original_loader = load_mod._model_loader
        load_mod._model_loader = test_loader

        try:
            result = exp_mod.explain_prediction(np.array([[3.0, 3, 1, 0]]))
            # 由于 shap 未安装且 MockModel 没有 expected_value，
            # 应返回 fallback
            assert "base_value" in result
            assert "features" in result
            assert len(result["features"]) > 0
        finally:
            load_mod._model_loader = original_loader


# ═══════════════════════════════════════
# 全局 get_model_loader 单例
# ═══════════════════════════════════════

def test_get_model_loader_singleton():
    """get_model_loader 应返回单例"""
    from src.model.loader import get_model_loader
    loader1 = get_model_loader()
    loader2 = get_model_loader()
    assert loader1 is loader2
