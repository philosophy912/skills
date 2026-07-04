# 测试指南

## 硬性要求

**每个 skill 脚本的单元测试行覆盖率必须 ≥ 90%。** `pyproject.toml` 的
`fail_under = 90` 会在 `python3 -m pytest` 时卡住不达标的合并。

- 新增脚本 → 必须同时写测试到 90%+
- 修改脚本 → 必须跑测试确认未掉覆盖率，新增分支补对应用例
- 覆盖率按 skill 脚本文件衡量

## 怎么跑

```bash
# 全部测试（CI 等价，在仓库根跑）
python3 -m pytest

# 单 skill 测试 + 覆盖率
cd skills/<skill-name>
python3 -m pytest --cov=scripts --cov-report=term-missing -q
```

## conftest.py

每个 skill 根目录放一个 `conftest.py`，把 `scripts/` 加入 `sys.path`：

```python
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_root / "scripts"))
```

这样测试里可以直接 `import <module>`，不需要 `PYTHONPATH`。

## mock 原则

1. **绝不连真实服务**：网络请求、数据库、外部 API 全部 mock。
2. **不依赖真实文件系统**：用 pytest 的 `tmp_path` fixture 创建临时目录，测试完自动清理。
3. **子进程调用 mock**：`subprocess.run` 用 `monkeypatch` 替换，不真跑 ffmpeg / curl。
4. **时间 mock**：涉及时间的逻辑用 `freezegun` 或手动注入时间戳，不依赖 `datetime.now()`。

## 测试组织

- 测试文件放 `tests/test_<模块名>.py`，与 `scripts/` 下模块一一对应。
- 一个测试类对应一个模块 / 一组相关功能，类名 `Test<Module>`。
- 测试函数名 `test_<行为描述>`，描述被测行为而非被测方法名。

## 示例

```python
from scripts.aggregate import aggregate


class TestAggregate:
    def test_merge_same_type_within_gap(self):
        """同类事件间隔 < merge_gap 应合并。"""
        frames = [...]
        events = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(events) == 1

    def test_drop_segment_below_min_frames(self):
        """帧数 < min_frames 的事件应被丢弃。"""
        ...
```

## 覆盖率盲区

写测试时注意覆盖：

- **错误分支**：校验失败、文件不存在、配置缺失等异常路径
- **边界值**：空列表、单元素、刚好等于阈值
- **平台分支**：`sys.platform` 相关的 `if` 分支（用 `monkeypatch` 模拟）
- **降级路径**：可选依赖缺失时的 fallback 逻辑
