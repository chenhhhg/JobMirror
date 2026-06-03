"""SHAP 解释器：为单个预测生成瀑布图数据"""

import numpy as np
from typing import Dict
from .loader import get_model_loader


def explain_prediction(features: np.ndarray) -> Dict:
    """计算 SHAP 值，返回瀑布图数据

    Args:
        features: 与训练时一致的 feature array (shape: 1, n_features)

    Returns:
        {
            "base_value": float,        # 基线预测值
            "predicted": float,         # 最终预测值
            "features": [               # 各特征贡献（按 |贡献值| 排序）
                {"name": str, "value": any, "contribution": float},
            ]
        }
    """
    try:
        import shap
    except ImportError:
        return _fallback_shap(features)

    loader = get_model_loader()
    if not loader.is_loaded:
        return _fallback_shap(features)

    try:
        model = loader.model
        preprocessor = loader.preprocessor

        # 获取特征名
        feature_names = preprocessor.get("feature_names_") if isinstance(preprocessor, dict) else None
        if feature_names is None:
            feature_names = [f"f{i}" for i in range(features.shape[1])]

        explainer = shap.TreeExplainer(model)
        shap_values = explainer.shap_values(features)

        base_value = float(explainer.expected_value) if hasattr(explainer, "expected_value") else 0
        predicted = float(model.predict(features)[0])

        features_list = []
        for i in range(len(feature_names)):
            features_list.append({
                "name": str(feature_names[i]),
                "value": _val(features[0, i]),
                "contribution": round(float(shap_values[0, i]), 3),
            })

        # 按 |contribution| 排序
        features_list.sort(key=lambda x: -abs(x["contribution"]))

        return {
            "base_value": round(base_value, 1),
            "predicted": round(predicted, 1),
            "features": features_list,
        }

    except Exception as e:
        print(f"  ⚠ SHAP 计算失败: {e}")
        return _fallback_shap(features)


def _fallback_shap(features: np.ndarray) -> Dict:
    """无 SHAP 时的降级方案"""
    return {
        "base_value": 0,
        "predicted": 0,
        "features": [{"name": "N/A", "value": "模型未就绪", "contribution": 0}],
    }


def _val(x) -> any:
    if isinstance(x, (np.floating, float)):
        return round(float(x), 2)
    if isinstance(x, (np.integer, int)):
        return int(x)
    return str(x)
