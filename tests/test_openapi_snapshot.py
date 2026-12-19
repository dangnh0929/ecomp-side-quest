import json

from src.api.export_openapi import SCHEMA
from src.api.main import app


def test_frontend_api_schema_matches_the_backend():
    committed = json.loads(SCHEMA.read_text(encoding="utf-8"))

    assert committed == app.openapi(), (
        "The API changed: run `python -m src.api.export_openapi`, then `npm --prefix frontend run gen:api`."
    )
