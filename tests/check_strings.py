# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every text of the interface must exist in both translations. Run with any Python 3: python tests/check_strings.py"""
import ast
import re
import sys
from pathlib import Path

ADDON = Path(__file__).parent.parent / "arqboom_rev_mode"
CALLS = {"tr": 0, "Refusal": 0, "heading": 1, "title": 1, "section": 0, "line": 1, "note": 1, "branch": 2, "field": 3}


def texts(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name in CALLS and len(node.args) > CALLS[name]:
                for part in ast.walk(node.args[CALLS[name]]):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str) and part.value[:1].isupper() and not part.value.isupper() and not part.value.startswith("Ifc"):
                        yield part.value
            if name == "Command":
                yield node.args[0].value
                yield node.args[2].value
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in {"TABS", "SIDES", "FIELDS", "KIND_NAMES", "STEPS", "STATES", "COLUMNS"}:
            for part in ast.walk(node.value):
                if isinstance(part, ast.Constant) and re.match(r"([A-Z0-9][a-zA-Z]*[a-z]|3D)", part.value) and not part.value.isupper():
                    yield part.value


def strings(language):
    tree = ast.parse((ADDON / "translations" / f"{language}.py").read_text(encoding="utf-8"))
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign))


used = {t for file in ADDON.glob("*.py") for t in texts(ast.parse(file.read_text(encoding="utf-8")))}
portuguese, spanish = strings("pt_br"), strings("es")
missing = {name: sorted(used - table.keys()) for name, table in (("pt_br", portuguese), ("es", spanish))}
print(len(used), "texts used;", "missing:", missing, "; only in one:", sorted(portuguese.keys() ^ spanish.keys()))
sys.exit(any(missing.values()) or portuguese.keys() != spanish.keys())
