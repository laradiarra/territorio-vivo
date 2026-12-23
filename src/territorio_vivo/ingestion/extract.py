"""
Módulo de extração de dados geoespaciais.

Responsável por realizar a leitura de fontes de dados
vetoriais e disponibilizá-las em memória como GeoDataFrames.

Não realiza transformações de negócio, cálculos
geoespaciais ou persistência dos dados processados.
"""

from pathlib import Path

import geopandas as gpd


def read_vector_file(
    path: str | Path,
    encoding: str | None = None,
) -> gpd.GeoDataFrame:
    """Lê um arquivo vetorial e retorna um GeoDataFrame."""

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {path}"
        )

    return gpd.read_file(
        path,
        engine="pyogrio",
        encoding=encoding,
    )