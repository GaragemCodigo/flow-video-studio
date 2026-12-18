#!/usr/bin/env python3
"""Gate de sanitizacao, sintaxe e validacao do kit flow-video-studio."""

from __future__ import annotations

import json
import os
import py_compile
import re
import subprocess
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent

# Padroes proibidos (montados dinamicamente para nao aparecerem literais no kit)
FORBIDDEN_PARTS = [
    ("diego", "araujo"),
    ("jc", "resgate"),
    ("eng", "diegoaraujo"),
    ("boleto", "azap"),
    ("8897", "28e9"),
    ("a3e9", "bb9c"),
    ("UC2zeQ7xj", "M0exu2zTjjzO_Cw"),
    ("jev", ".js"),
    ("9", "router"),
]
FORBIDDEN_PATTERNS = ["".join(parts).lower() for parts in FORBIDDEN_PARTS]

SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", "_frames"}


def iter_kit_files() -> list[Path]:
    files: list[Path] = []
    for root, dirs, filenames in os.walk(KIT_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in filenames:
            files.append(Path(root) / name)
    return sorted(files)


def check_sanitization(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.resolve() == Path(__file__).resolve():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError as exc:
            errors.append(f"Erro ao ler {path}: {exc}")
            continue
        for pat in FORBIDDEN_PATTERNS:
            if pat in text:
                rel = path.relative_to(KIT_ROOT)
                errors.append(f"Vazamento detectado em {rel}: padrao '{pat}'")
    return errors


def check_python_syntax(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix != ".py":
            continue
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            rel = path.relative_to(KIT_ROOT)
            errors.append(f"Erro de sintaxe em {rel}: {exc}")
    return errors


def check_shell_syntax(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix != ".sh":
            continue
        res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        if res.returncode != 0:
            rel = path.relative_to(KIT_ROOT)
            errors.append(f"Erro bash -n em {rel}: {res.stderr.strip()}")
    return errors


def check_examples() -> list[str]:
    errors: list[str] = []
    cenas_files = sorted(KIT_ROOT.glob("examples/*/cenas.json"))
    if len(cenas_files) < 4:
        errors.append(f"Esperados >= 4 examples/*/cenas.json, encontrados {len(cenas_files)}")
        return errors

    for path in cenas_files:
        rel = path.relative_to(KIT_ROOT)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"JSON invalido em {rel}: {exc}")
            continue

        if not isinstance(data, list) or not data:
            errors.append(f"{rel} deve ser uma lista nao vazia de prompts")
            continue

        for idx, prompt in enumerate(data):
            if not isinstance(prompt, str):
                errors.append(f"{rel}[{idx}] deve ser string")
                continue
            if "português do Brasil" not in prompt:
                errors.append(f"{rel}[{idx}] sem 'português do Brasil'")
            if "sem estampa" not in prompt:
                errors.append(f"{rel}[{idx}] sem 'sem estampa'")
            if not re.search(r'"[^"]{10,}"', prompt):
                errors.append(f"{rel}[{idx}] sem fala entre aspas")

    for json_path in sorted(KIT_ROOT.glob("examples/**/*.json")):
        try:
            json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            rel = json_path.relative_to(KIT_ROOT)
            errors.append(f"JSON invalido em {rel}: {exc}")

    return errors


def main() -> int:
    files = iter_kit_files()
    errors: list[str] = []
    errors.extend(check_sanitization(files))
    errors.extend(check_python_syntax(files))
    errors.extend(check_shell_syntax(files))
    errors.extend(check_examples())

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    py_count = sum(1 for f in files if f.suffix == ".py")
    sh_count = sum(1 for f in files if f.suffix == ".sh")
    ex_count = len(list(KIT_ROOT.glob("examples/*/cenas.json")))
    print(f"OK: {len(files)} arquivos verificados ({py_count} .py, {sh_count} .sh, {ex_count} examples) — zero vazamentos, sintaxe e prompts validos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
