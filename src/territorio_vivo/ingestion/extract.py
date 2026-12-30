"""
Módulo de extração de dados geoespaciais.

Responsável por realizar a leitura de fontes de dados
vetoriais e disponibilizá-las em memória como GeoDataFrames.

Não realiza transformações de negócio, cálculos
geoespaciais ou persistência dos dados processados.
"""

from pathlib import Path

import geopandas as gpd
import pyogrio


SHAPEFILE_DRIVER = "ESRI Shapefile"
SHAPEFILE_SIGNATURE = (9994).to_bytes(4, "big")


def read_vector_file(
    path: str | Path,
    encoding: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
) -> gpd.GeoDataFrame:
    """Lê um arquivo vetorial e retorna um GeoDataFrame.

    Com `bbox` (no CRS da fonte), só as feições que a intersectam são carregadas.
    """

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {path}"
        )

    return gpd.read_file(
        path,
        engine="pyogrio",
        encoding=encoding,
        bbox=bbox,
    )


def check_shapefile_signature(path: str | Path) -> None:
    """Confere a assinatura do `.shp` sem acionar o GDAL.

    Deve preceder qualquer acesso pelo GDAL, inclusive a leitura de metadados.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    with path.open("rb") as file:
        if file.read(4) != SHAPEFILE_SIGNATURE:
            raise ValueError(f"O arquivo não é um Shapefile: {path}")


def read_shapefile(
    path: str | Path,
    encoding: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
) -> gpd.GeoDataFrame:
    """Lê um Shapefile, recusando outros formatos com extensão .shp.

    O GDAL escolhe o driver pelo conteúdo. Um arquivo VRT renomeado,
    por exemplo, pode ler outros arquivos ou acessar a rede.
    Lança ValueError quando o formato não é o esperado.
    """
    path = Path(path)
    # Antes do GDAL: a simples abertura de um VRT já pode acessar a rede.
    check_shapefile_signature(path)

    # A assinatura pode ser forjada: confirma o driver que o GDAL escolheu.
    driver = pyogrio.read_info(path, encoding=encoding)["driver"]
    if driver != SHAPEFILE_DRIVER:
        raise ValueError(f"Driver inesperado para {path}: {driver}")

    return read_vector_file(path, encoding=encoding, bbox=bbox)
