"""1-Click Clean-Room Launcher for BaDu Mall Management System (API + Web UI)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import uvicorn  # noqa: E402
from badu_mall.presentation.api_app import create_app  # noqa: E402
from badu_mall.presentation.composition_root import build_application  # noqa: E402


def main() -> None:
    container = build_application()
    app = create_app(container)
    print(f"Starting {container.settings.app_name} v{container.settings.version}")
    print(f"Database: {container.settings.db_path}")
    print(f"Listening at http://{container.settings.host}:{container.settings.port}")
    uvicorn.run(app, host=container.settings.host, port=container.settings.port)


if __name__ == "__main__":
    main()
