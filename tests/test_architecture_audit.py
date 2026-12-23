"""Architecture & Clean-Layering Audit Tests (AST Import Inspection — Rubric 4.3)."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "badu_mall"
FORBIDDEN_CORE_IMPORTS = {"sqlite3", "fastapi", "uvicorn", "starlette", "openpyxl", "reportlab"}


class TestArchitectureLayering(unittest.TestCase):
    def _imports_in_dir(self, sub_dir: Path) -> list[tuple[Path, str]]:
        found: list[tuple[Path, str]] = []
        for py_file in sub_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        found.append((py_file, alias.name.split(".")[0]))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    found.append((py_file, node.module.split(".")[0]))
        return found

    def test_domain_layer_has_zero_sql_or_web_imports(self) -> None:
        # Arrange / Act
        imports = self._imports_in_dir(SRC_ROOT / "domain")
        violations = [(str(p), m) for p, m in imports if m in FORBIDDEN_CORE_IMPORTS or m == "badu_mall"]
        # Assert: domain only uses relative imports & stdlib (no sqlite3, fastapi, infrastructure, application)
        self.assertEqual(violations, [], f"Domain layer leaked forbidden imports: {violations}")

    def test_application_layer_has_zero_sql_or_web_imports(self) -> None:
        # Arrange / Act
        imports = self._imports_in_dir(SRC_ROOT / "application")
        violations = [(str(p), m) for p, m in imports if m in FORBIDDEN_CORE_IMPORTS]
        for py_file in (SRC_ROOT / "application").rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            self.assertNotIn("infrastructure", content, f"BLL imported Infrastructure in {py_file}")
            self.assertNotIn("presentation", content, f"BLL imported Presentation in {py_file}")
        self.assertEqual(violations, [], f"Application layer leaked forbidden imports: {violations}")

    def test_zero_dynamic_sql_and_zero_empty_except_in_source(self) -> None:
        # Arrange / Act: AST audit across all src/ files (Rubric 2.2)
        sql_interp: list[str] = []
        empty_excepts: list[str] = []
        for py_file in SRC_ROOT.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                        empty_excepts.append(f"{py_file.name}:{node.lineno}")
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Attribute) and node.func.attr == "execute":
                        if node.args and isinstance(node.args[0], (ast.JoinedStr, ast.BinOp)):
                            sql_interp.append(f"{py_file.name}:{node.lineno}")
        # Assert
        self.assertEqual(sql_interp, [], f"Dynamic SQL interpolation found: {sql_interp}")
        self.assertEqual(empty_excepts, [], f"Empty except: pass found: {empty_excepts}")

    def test_zero_hardcoded_local_paths_in_config_source_and_readme(self) -> None:
        # Arrange / Act: Clean-room check (Rubric 1.4 & 2.3)
        repo_root = SRC_ROOT.parents[1]
        targets = list(SRC_ROOT.rglob("*.py")) + list((repo_root / "config").glob("*.json")) + [repo_root / "README.md"]
        leaks: list[str] = []
        for path in targets:
            text = path.read_text(encoding="utf-8")
            for marker in ("C:\\Users\\", "c:/Users/", "file:///"):
                if marker in text:
                    leaks.append(f"{path.name} contains {marker}")
        # Assert
        self.assertEqual(leaks, [], f"Hardcoded local paths found: {leaks}")
