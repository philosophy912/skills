"""pytest 配置：把 skill 根目录加入 sys.path，让 `from scripts.xxx` 可用。"""

import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_root))
