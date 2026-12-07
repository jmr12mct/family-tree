from __future__ import annotations

import json
import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from familytree.config import Settings  # noqa: E402
from familytree.main import create_app  # noqa: E402


def export_openapi_schema(output_path: Path) -> None:
    app = create_app(Settings(), init_store=False)
    schema = app.openapi()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    output_path.write_text(serialized, encoding="utf-8")


def main() -> None:
    backend_dir = Path(__file__).resolve().parent.parent
    export_openapi_schema(backend_dir / "openapi.json")


if __name__ == "__main__":
    main()
