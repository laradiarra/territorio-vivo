"""Publicação segura de arquivos: proteção das fontes e substituição atômica.

Compartilhado pelos pipelines. Não conhece regras de negócio nem formatos.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from territorio_vivo.quality.errors import QualityError


def _aliases(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve() or (
        a.exists() and b.exists() and a.samefile(b)
    )


def check_paths(inputs: list[Path], outputs: list[Path]) -> None:
    """Protege as fontes e os arquivos auxiliares do SQLite até antes de sua criação."""
    for source in inputs:
        if not source.is_file():
            raise FileNotFoundError(source)
    for i, output in enumerate(outputs):
        if output.is_symlink() or (output.exists() and not output.is_file()):
            raise ValueError(f"Destino deve ser um arquivo regular: {output}")
        if any(_aliases(output, p) for p in inputs + outputs[:i]):
            raise ValueError(f"Destino colide com uma entrada ou outra saída: {output}")
        for source in inputs:
            # O SQLite pode utilizar o caminho físico mesmo quando o GPKG é um link.
            for path in {source, source.resolve()}:
                for suffix in ("-wal", "-shm", "-journal"):
                    auxiliary = path.with_name(path.name + suffix)
                    if _aliases(output, auxiliary):
                        raise ValueError(f"Destino colide com arquivo auxiliar: {output}")


@contextmanager
def atomic_path(output: str | Path) -> Iterator[Path]:
    """Publica um arquivo por substituição atômica no mesmo sistema de arquivos."""
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Fecha o temporário antes da escrita: compatível com Windows.
    with tempfile.NamedTemporaryFile(
        dir=target.parent, prefix=f".{target.stem}.", suffix=target.suffix, delete=False
    ) as tmp:
        staging = Path(tmp.name)
    try:
        yield staging
        if not staging.is_file() or staging.stat().st_size == 0:
            raise QualityError(f"Arquivo de saída vazio ou ausente: {target}")
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)
