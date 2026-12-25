# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the add-on is allowed to do on somebody's computer. Run with any Python 3.11+: python tests/test_security.py

Reads the source and the zip without running them: no network, no other programs, no code taken from text or from the
project, a single place that writes a file, no hidden or unexpected files, and the same code in the zip as here.
"""
import ast
import re
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
ADDON = ROOT / "arqboom_rev_mode"
ALLOWED = {"bpy", "numpy", "bpy_extras", "mathutils", "gpu", "gpu_extras", "blf", "bonsai", "ifcopenshell", "ifc5d",
           "collections", "contextlib", "csv", "datetime", "hashlib", "locale", "math", "pathlib", "time"}
ONLY_IN = {("isometric.py", "sys")}               # to find the Floor Viewer, which Blender already loaded
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "system", "popen", "unlink", "rmtree", "rmdir",
                   "write_text", "write_bytes", "script_execute", "url_open", "python_file_run", "import_module", "driver_add", "globals"}
problems = []


def check(ok, text):
    print("ok  " if ok else "FAIL", text)
    if not ok:
        problems.append(text)


sources = {p.relative_to(ADDON).as_posix(): p.read_text(encoding="utf-8") for p in ADDON.rglob("*.py")}
imports, calls, opens = set(), set(), []
for name, source in sources.items():
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports |= {(name, a.name.split(".")[0]) for a in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level:
            imports.add((name, node.module.split(".")[0]))
        elif isinstance(node, ast.Call):
            called = getattr(node.func, "id", getattr(node.func, "attr", ""))
            calls.add((name, called))
            if called == "open" and isinstance(node.func, ast.Name):
                opens.append(name)
everything = "\n".join(sources.values())
check(not {i for i in imports if i[1] not in ALLOWED and i not in ONLY_IN}, "only imports modules without network or other programs")
check(not {c for c in calls if c[1] in FORBIDDEN_CALLS}, "never runs text as code, runs programs or deletes files")
check(opens == ["quantities.py"], "opens a file in one place only: the spreadsheet that the user asks for")
check(not re.search(r"https?://|ftp://", everything), "has no internet address")
check(not re.search(r"(password|passwd|api_?key|secret|token)\s*=", everything, re.I), "has no password or key")
check(not re.search(r"(/home/|/root/|/mnt/|[A-Z]:\\\\Users)", everything), "has no folder of the author's computer")
check(everything.isprintable() or not re.search("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", everything), "has no invisible characters")

manifest = tomllib.loads((ADDON / "blender_manifest.toml").read_text(encoding="utf-8"))
check(set(manifest.get("permissions", {})) == {"files"}, "asks Blender only for the permission to save files, not for network")
check("wheels" not in manifest, "brings no program library along")

for path in sorted((ROOT / "dist").glob("*.zip")):
    with zipfile.ZipFile(path) as package:
        inside = {i.filename: i for i in package.infolist() if not i.is_dir()}
        check(package.testzip() is None and all(".." not in n and not n.startswith(("/", "\\")) and ":" not in n for n in inside), f"{path.name}: whole, and unpacks only into its own folder")
        check(all((i.external_attr >> 16) & 0o170000 != 0o120000 for i in inside.values()), f"{path.name}: has no links to other files")
        check(all(n.endswith((".py", ".toml")) or n == "LICENSE" for n in inside), f"{path.name}: only has source code, the manifest and the licence")
        if path.name == f"{manifest['id']}-{manifest['version']}.zip":
            same = all(n in inside and package.read(n).decode() == s for n, s in sources.items())
            check(same and len([n for n in inside if n.endswith(".py")]) == len(sources), f"{path.name}: is the same code as in this folder")
sys.exit(bool(problems))
