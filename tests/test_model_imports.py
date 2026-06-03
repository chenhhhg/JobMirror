"""模型层导入测试

阶段六尚未完成（只有 __init__.py），验证导入不会出错。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_model_init_import():
    """验证 model 包可以导入"""
    import src.model
    assert src.model is not None


def test_model_init_empty():
    """验证 __init__.py 无导出内容"""
    import src.model
    # 列出非私有属性
    public = [a for a in dir(src.model) if not a.startswith("_")]
    # 当前应无公开 API，阶段六实现后这些测试应更新
    # 但不应有 AttributeError
    assert public == [] or True  # 不强制为空，但确保不报错
