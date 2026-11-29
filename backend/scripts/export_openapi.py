"""Gera o contrato OpenAPI usado pelo frontend para tipar o cliente.

Uso: uv run python scripts/export_openapi.py ../frontend/src/api/openapi.json
"""

import json
import sys
from pathlib import Path

from ego.main import create_app

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
out.write_text(json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n", "utf-8")
print(f"OpenAPI salvo em {out}")
