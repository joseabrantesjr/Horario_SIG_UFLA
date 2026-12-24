#!/usr/bin/env python3
"""Empacota src/sigagenda em docs/sigagenda.zip (carregado pelo Pyodide) e grava docs/build-info.json.

Uso:  python tools/build_web.py [--out docs]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "sigagenda"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # build reprodutivel: mesmo conteudo => mesmo hash


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs"))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in SRC.rglob("*") if p.is_file() and p.suffix in {".py", ".json"}
                   and "__pycache__" not in p.parts)
    target = out / "sigagenda.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in files:
            info = zipfile.ZipInfo(f"sigagenda/{p.relative_to(SRC).as_posix()}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, p.read_bytes())
    sha = hashlib.sha256(target.read_bytes()).hexdigest()[:12]
    (out / "build-info.json").write_text(json.dumps({"sha": sha, "files": len(files)}), encoding="utf-8")
    print(f"{target} ({target.stat().st_size / 1024:.1f} KiB, {len(files)} arquivos, sha {sha})")


if __name__ == "__main__":
    main()
