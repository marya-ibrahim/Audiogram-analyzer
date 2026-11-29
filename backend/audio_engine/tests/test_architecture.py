"""
حارس المعمارية: يتحقق من اتجاه الاعتماد بين الطبقات (يفحص الاستيرادات فقط).

    api  →  services  →  repositories  →  models
                 └────→  domain  (بلا Django إطلاقاً)
"""
import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]

# (مجلد/ملف, الوحدات الممنوع استيرادها منه)
RULES = [
    ("audio_engine/domain", ["django", "rest_framework", "audio_engine.models",
                             "audio_engine.repositories", "audio_engine.services", "audio_engine.api"]),
    ("audio_engine/repositories", ["rest_framework", "audio_engine.services", "audio_engine.api"]),
    ("audio_engine/services", ["rest_framework", "audio_engine.api", "audio_engine.models"]),
    ("audio_engine/models.py", ["audio_engine.services", "audio_engine.repositories", "audio_engine.api"]),
    ("users/repositories", ["rest_framework", "users.services", "users.api"]),
    ("users/services", ["rest_framework", "users.api", "users.models"]),
    ("users/models.py", ["users.services", "users.repositories", "users.api"]),
    ("common", ["audio_engine", "users"]),
]


def _imports(py_file: Path):
    """يرجع أسماء الوحدات المستوردة (مطلقة + نسبية محوّلة لمسار مطلق)."""
    pkg = ".".join(py_file.relative_to(BACKEND).with_suffix("").parts[:-1])
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)]
                yield ".".join(base + ([node.module] if node.module else []))
                for a in node.names:  # from .. import repositories
                    yield ".".join(base + ([node.module] if node.module else []) + [a.name])
            elif node.module:
                yield node.module


def _files(target: str):
    p = BACKEND / target
    return [p] if p.is_file() else sorted(p.rglob("*.py"))


def test_layer_dependencies_are_respected():
    violations = []
    for target, forbidden in RULES:
        for f in _files(target):
            for imported in set(_imports(f)):
                for bad in forbidden:
                    if imported == bad or imported.startswith(bad + "."):
                        violations.append(f"{f.relative_to(BACKEND)} imports {imported} (forbidden: {bad})")
    assert not violations, "\n".join(violations)
