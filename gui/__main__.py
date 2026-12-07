# ==============================================================================
# || NAME     : gui/__main__.py
# || FUNCTION : Start the optional web GUI with ``python -m gui``.
# ==============================================================================
"""GUI launcher."""

from __future__ import annotations

import threading
import webbrowser

import uvicorn

from dear_ai_text_me import Settings, configure_logging

from .app import create_app
from .settings import GuiSettings


# ******************************************************************************
# * ENTRY POINT
# ******************************************************************************
def main() -> None:
    """Configure logging, optionally open the browser, and serve the GUI."""
    gui = GuiSettings()
    configure_logging(Settings())
    url = f"http://{gui.host}:{gui.port}"
    print(f"Dear AI, Text Me - GUI on {url}  (Ctrl+C to stop)")
    if gui.open_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(gui), host=gui.host, port=gui.port, log_level="warning")


if __name__ == "__main__":
    main()
