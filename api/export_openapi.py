"""Write the API's OpenAPI schema to docs/openapi.json: `python -m api.export_openapi`.

A test fails when the committed file differs from what the app generates, and the React app's
types are generated from this file (V17).
"""

import json
from pathlib import Path

from api.main import create_app

OUT = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"


def schema_text() -> str:
    schema = create_app(warm_up=False).openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    OUT.write_text(schema_text(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
