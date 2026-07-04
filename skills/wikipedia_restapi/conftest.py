"""pytest 配置：把 scripts/ 加入 sys.path，让 `import wikipedia_api` 可用。"""

import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_root / "scripts"))
