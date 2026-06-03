"""薪资预测器：加载 XGBoost 模型进行预测，输出 20th/80th 分位数区间"""

import numpy as np
from typing import Dict, Optional
from .loader import get_model_loader


def predict_salary(features: np.ndarray) -> Dict:
    """薪资预测，返回中位数 + 预测区间

    Args:
        features: 与训练时一致的 feature array (shape: 1, n_features 或 n_samples, n_features)

    Returns:
        {
            "median": float,
            "p20": float,
            "p80": float,
        }
    """
    loader = get_model_loader()
    if not loader.is_loaded:
        return {"median": 0, "p20": 0, "p80": 0}

    try:
        model = loader.model

        # 确保是 2D
        if features.ndim == 1:
            features = features.reshape(1, -1)

        # 主预测
        preds = model.predict(features)

        # 分位数预测（如果模型支持）
        try:
            # XGBoost 的 quantile 预测需要指定 objective
            preds_low = model.predict(features, quantile=0.2)
            preds_high = model.predict(features, quantile=0.8)
            return {
                "median": round(float(preds[0]), 1),
                "p20": round(float(preds_low[0]), 1),
                "p80": round(float(preds_high[0]), 1),
            }
        except (TypeError, ValueError):
            pass

        # 降级：基于训练集残差估计区间（简单近似）
        try:
            pre = loader.preprocessor
            residual_std = pre.get("residual_std_", 5.0) if isinstance(pre, dict) else 5.0
            return {
                "median": round(float(preds[0]), 1),
                "p20": round(float(preds[0] - 1.28 * residual_std), 1),
                "p80": round(float(preds[0] + 1.28 * residual_std), 1),
            }
        except Exception:
            return {
                "median": round(float(preds[0]), 1),
                "p20": round(float(preds[0] * 0.7), 1),
                "p80": round(float(preds[0] * 1.3), 1),
            }

    except Exception as e:
        print(f"  ⚠ 预测失败: {e}")
        return {"median": 0, "p20": 0, "p80": 0}
