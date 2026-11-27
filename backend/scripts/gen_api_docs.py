"""Prints the endpoint list from the OpenAPI schema. Used to refresh docs/API.md after adding routes."""
from app.main import app

for path, ops in sorted(app.openapi()["paths"].items()):
    for method, op in ops.items():
        print(f"{method.upper():6} {path:55} {(op.get('description') or op.get('summary') or '').splitlines()[0]}")
