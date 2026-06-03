"""XGBoost 模型训练脚本

特征工程 → 5折交叉验证调参 → 训练 → 保存模型 + 预处理器
"""

import os
import sys
import pickle
import json
import pandas as pd
import numpy as np
from typing import Tuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ── 配置 ───────────────────
DATA_PATH = "data/cleaned/cleaned_data.parquet"
MODEL_DIR = "data/models"
VOCAB_PATH = "data/skill_vocab.json"
TARGET = "salary_min_k"
TEST_SIZE = 0.2
RANDOM_SEED = 42


def build_features(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, list]:
    """构建特征矩阵和目标变量

    Returns:
        X: 特征矩阵 (n_samples, n_features)
        y: 目标向量 (n_samples,)
        feature_names: 特征名列表
    """
    origin = df.copy()

    # ── 基础特征 ──
    # 经验年数
    X_list = []
    feature_names = []

    # 基础特征
    # 经验（2D 列向量）
    exp = origin["experience_years"].fillna(origin["experience_years"].median()).values.reshape(-1, 1)
    X_list.append(exp)
    feature_names.append("experience_years")

    # 学历
    edu = origin["education_level"].fillna(3).values.reshape(-1, 1)
    X_list.append(edu)
    feature_names.append("education_level")

    # ── 类别特征 one-hot ──
    for col in ("city", "industry"):
        dummies = pd.get_dummies(origin[col], prefix=col, drop_first=True)
        X_list.append(dummies.values.astype(float))
        feature_names.extend(dummies.columns.tolist())

    # ── 技能 one-hot ──
    from src.cleaning.skill_extractor import SkillExtractor
    skill_ext = SkillExtractor(VOCAB_PATH)
    skill_list = sorted(skill_ext.skills_data.keys())
    skill_matrix = np.zeros((len(origin), len(skill_list)), dtype=float)

    for i, skills_str in enumerate(origin["skills"]):
        if isinstance(skills_str, str) and skills_str:
            for s in skills_str.split(";"):
                s = s.strip()
                if s in skill_list:
                    skill_matrix[i, skill_list.index(s)] = 1.0

    X_list.append(skill_matrix)
    feature_names.extend(skill_list)

    # 目标
    y = origin[TARGET].values

    X = np.hstack(X_list)
    return X, y, feature_names


def train():
    """训练主流程"""
    os.makedirs(MODEL_DIR, exist_ok=True)

    print("=" * 60)
    print("XGBoost 薪资预测模型训练")
    print("=" * 60)

    # ── 加载数据 ──
    df = pd.read_parquet(DATA_PATH)
    df = df.dropna(subset=[TARGET])
    df = df[df[TARGET] >= 2]  # 确保合理薪资
    print(f"数据: {len(df)} 条")

    # ── 特征工程 ──
    X, y, feature_names = build_features(df)
    print(f"特征维度: {X.shape}")
    print(f"特征数: {len(feature_names)}")

    # ── 训练/测试分割 ──
    from sklearn.model_selection import train_test_split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, random_state=RANDOM_SEED
    )
    print(f"训练集: {len(X_train)}, 测试集: {len(X_test)}")

    # ── XGBoost 模型 ──
    import xgboost as xgb

    model = xgb.XGBRegressor(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.08,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=1.0,
        reg_lambda=2.0,
        random_state=RANDOM_SEED,
        n_jobs=-1,
        verbosity=0,
    )

    # ── 5折交叉验证 ──
    from sklearn.model_selection import cross_val_score
    print("\n5折交叉验证...")
    cv_scores = cross_val_score(
        model, X_train, y_train, cv=5,
        scoring="neg_mean_absolute_error", n_jobs=-1
    )
    cv_mae = -cv_scores
    print(f"CV MAE: {cv_mae.mean():.2f}K ± {cv_mae.std():.2f}K")
    print(f"  各折: {[f'{s:.2f}' for s in cv_mae]}")

    # ── 全量训练 ──
    print("\n全量训练...")
    model.fit(X_train, y_train)

    # ── 测试集评估 ──
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    y_pred = model.predict(X_test)
    test_mae = mean_absolute_error(y_test, y_pred)
    test_rmse = np.sqrt(mean_squared_error(y_test, y_pred))
    test_r2 = r2_score(y_test, y_pred)
    print(f"\n测试集评估:")
    print(f"  MAE: {test_mae:.2f}K")
    print(f"  RMSE: {test_rmse:.2f}K")
    print(f"  R²: {test_r2:.3f}")

    # ── 保存模型 ──
    model_path = os.path.join(MODEL_DIR, "xgboost.pkl")
    with open(model_path, "wb") as f:
        pickle.dump(model, f)
    print(f"\n✅ 模型已保存: {model_path} ({os.path.getsize(model_path) / 1024:.1f} KB)")

    # ── 训练集评估（用于残差计算） ──
    train_pred = model.predict(X_train)
    residuals = y_train - train_pred

    # ── 保存预处理器（特征名等元数据） ──
    preprocessor = {
        "feature_names_": feature_names,
        "skill_vocab_path_": VOCAB_PATH,
        "residual_std_": float(np.std(residuals)),
        "train_mae_": float(mean_absolute_error(y_train, train_pred)),
    }

    preprocessor_path = os.path.join(MODEL_DIR, "preprocessor.pkl")
    with open(preprocessor_path, "wb") as f:
        pickle.dump(preprocessor, f)
    print(f"✅ 预处理器已保存: {preprocessor_path}")

    # ── 训练报告 ──
    report = {
        "data_size": len(df),
        "feature_count": X.shape[1],
        "cv_mae_mean": round(cv_mae.mean(), 2),
        "cv_mae_std": round(cv_mae.std(), 2),
        "test_mae": round(test_mae, 2),
        "test_rmse": round(test_rmse, 2),
        "test_r2": round(test_r2, 3),
        "residual_std": round(np.std(residuals), 2),
        "train_mae": round(mean_absolute_error(y_train, train_pred), 2),
    }
    report_path = os.path.join(MODEL_DIR, "training_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"✅ 训练报告已保存: {report_path}")
    print(json.dumps(report, indent=2))

    return model, preprocessor


if __name__ == "__main__":
    train()
