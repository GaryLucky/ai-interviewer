"""Prevent the coupling removed by the modularization from returning."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module]


def test_interview_domain_and_storage_do_not_own_material_library():
    base = APP / "modules/interviews"
    for folder in ("domain", "infrastructure"):
        for path in (base / folder).rglob("*.py"):
            assert not any(name.startswith("app.modules.materials") for name in _imports(path)), path


def test_interview_http_layer_does_not_import_material_http_layer():
    for path in (APP / "modules/interviews/interfaces").rglob("*.py"):
        assert not any(name.startswith("app.modules.materials.interfaces") for name in _imports(path)), path


def test_material_application_does_not_depend_on_http_or_parsing_implementations():
    for path in (APP / "modules/materials/application").rglob("*.py"):
        for name in _imports(path):
            assert not name.startswith(("fastapi", "app.modules.materials.interfaces", "app.modules.materials.infrastructure")), path
