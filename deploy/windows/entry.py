"""PyInstaller 的進入點，兩個執行檔共用：ClipTwinApp.exe 開桌面視窗，cliptwin.exe 是命令列。"""

import sys
from pathlib import Path

from cliptwin.cli import _data_dir, app

if Path(sys.executable).stem.lower() == "cliptwinapp":
    import os

    from cliptwin.ui.window import main

    home = os.environ.get("CLIPTWIN_HOME")
    main(_data_dir(Path(home) if home else None))
else:
    app()
