"""Entry point. Run with python main.py."""
import os
import sys
from pathlib import Path
import webview
from backend.api import API


def main():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    # Use only bundled, local frontend resources, not remote sites.
    os.chdir(root)
    api = API()
    api._window = webview.create_window(
        "SteganoLab", "frontend/index.html", js_api=api,
        width=1150, height=800, min_size=(760, 580), resizable=True,
        background_color="#101217", text_select=True,
    )
    webview.start(debug=False, private_mode=True)


if __name__ == "__main__":
    main()
