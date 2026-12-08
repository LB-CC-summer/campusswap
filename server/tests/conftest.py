import sys
from pathlib import Path

# 让测试能直接 import server/ 下的包（config、core、modules…），
# 不依赖安装成包，也不需要把 server 加进 PYTHONPATH。
SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))
