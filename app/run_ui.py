"""Pin this preview's web dependency without modifying the BirdBox environment."""
from pathlib import Path
import os
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / ".web-deps"))
from streamlit.web import cli

port = int(os.environ.get('ECOSOUND_UI_PORT', '8767'))
if not 1024 <= port <= 65535:
    raise ValueError('Invalid local UI port')
sys.argv = ["streamlit", "run", str(root / "app.py"), "--global.developmentMode", "false", "--client.toolbarMode", "minimal", "--server.address", "127.0.0.1",
            "--server.port", str(port), "--server.headless", "true", "--browser.gatherUsageStats", "false"]
cli.main()
