"""Rastreabilidade das execuções: identificação das fontes e relatórios JSON."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def _state(path: Path) -> dict:
    stat = path.stat()
    return {
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "device": stat.st_dev,
        "inode": stat.st_ino,
    }


def fingerprint(path: Path, use_hash: bool) -> dict:
    """Identifica a versão de um arquivo; o SHA-256 é opcional."""
    state = _state(path)
    result = {"path": str(path.resolve()), **state}
    if use_hash:
        with path.open("rb") as stream:
            result["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        if _state(path) != state:
            raise ValueError(f"Arquivo alterado durante a leitura: {path}")
    return result


def assert_unchanged(path: Path, snapshot: dict) -> None:
    """Impede publicar resultados de uma fonte modificada durante a execução."""
    current = _state(path)
    if current != {key: snapshot[key] for key in current}:
        raise ValueError(f"Fonte alterada durante o processamento: {path}")


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
