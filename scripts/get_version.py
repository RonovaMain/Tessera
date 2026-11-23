import re
from pathlib import Path

text = (Path(__file__).resolve().parents[1] / "src" / "tessera" / "__init__.py").read_text("utf-8")
print(re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1))
