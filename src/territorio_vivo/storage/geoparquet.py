"""Persistência de GeoDataFrames no formato GeoParquet.

Não conhece regras de negócio, caminhos da Funai ou o pipeline.
"""

from pathlib import Path
from tempfile import NamedTemporaryFile

import geopandas as gpd
from geopandas.testing import assert_geodataframe_equal


def read_geoparquet(path: str | Path) -> gpd.GeoDataFrame:
    """Recupera os atributos, a geometria e o CRS do arquivo."""
    return gpd.read_parquet(Path(path))


def write_geoparquet(
    gdf: gpd.GeoDataFrame,
    path: str | Path,
    *,
    compression: str = "zstd",
) -> Path:
    """Grava e valida o round-trip antes de substituir o destino.

    Um arquivo temporário no mesmo diretório impede que uma falha de
    escrita ou validação substitua um GeoParquet válido anterior.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Fecha o temporário antes da escrita: compatível com Windows.
    with NamedTemporaryFile(
        dir=path.parent, suffix=".parquet", prefix=".tmp-", delete=False
    ) as handle:
        temporary_path = Path(handle.name)

    try:
        gdf.to_parquet(temporary_path, compression=compression, index=False)
        recovered = read_geoparquet(temporary_path)
        assert_geodataframe_equal(
            gdf.reset_index(drop=True),
            recovered.reset_index(drop=True),
            check_dtype=True,
            check_crs=True,
        )
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)

    return path
