"""
Testes automatizados do módulo de extração.

Responsável por verificar se as funções de leitura
se comportam conforme seus contratos.
"""

import pyogrio
import pytest

from territorio_vivo.ingestion.extract import read_shapefile, read_vector_file


def test_read_nonexistent_file(tmp_path):
    """Verifica o tratamento de arquivos inexistentes."""

    path = tmp_path / "inexistente.shp"

    with pytest.raises(FileNotFoundError):
        read_vector_file(path)


@pytest.fixture
def shapefile(raw_tis, tmp_path):
    """Grava um Shapefile legítimo."""
    path = tmp_path / "legitimo.shp"
    raw_tis.to_file(path, engine="pyogrio", encoding="Windows-1252", index=False)
    return path


def write_vrt(path, source):
    """Cria um VRT, formato que redireciona a leitura para outra fonte."""
    path.write_text(
        '<OGRVRTDataSource><OGRVRTLayer name="legitimo">'
        f"<SrcDataSource>{source}</SrcDataSource>"
        "</OGRVRTLayer></OGRVRTDataSource>"
    )
    return path


def test_read_shapefile(shapefile, raw_tis):
    """Lê um Shapefile legítimo, preservando registros e acentos."""

    result = read_shapefile(shapefile, encoding="Windows-1252")

    assert len(result) == len(raw_tis)
    assert result["faixa_fron"].tolist() == ["Sim", "Não", "Não"]


def test_read_shapefile_nonexistent_file(tmp_path):
    """Preserva o erro de arquivo inexistente."""

    with pytest.raises(FileNotFoundError):
        read_shapefile(tmp_path / "inexistente.shp")


def test_disguised_vrt_is_rejected_before_gdal(shapefile, tmp_path, monkeypatch):
    """Recusa um VRT com extensão .shp sem que o GDAL o abra."""

    disguised = write_vrt(tmp_path / "falso.shp", shapefile.as_posix())
    # Confirma a ameaça: sem a proteção, o GDAL segue o redirecionamento.
    assert len(read_vector_file(disguised)) == 3

    def fail(*args, **kwargs):
        pytest.fail("O GDAL não deveria abrir o arquivo.")

    monkeypatch.setattr(pyogrio, "read_info", fail)
    with pytest.raises(ValueError, match="não é um Shapefile"):
        read_shapefile(disguised)


def test_disguised_geojson_is_rejected(raw_tis, tmp_path):
    """Recusa outros formatos vetoriais com extensão .shp."""

    source = tmp_path / "dados.geojson"
    raw_tis.to_file(source, driver="GeoJSON", engine="pyogrio")

    with pytest.raises(ValueError, match="não é um Shapefile"):
        read_shapefile(source.rename(tmp_path / "falso.shp"))


def test_unexpected_driver_is_rejected(shapefile, tmp_path, monkeypatch):
    """Recusa o driver inesperado mesmo quando a assinatura é aceita."""

    disguised = write_vrt(tmp_path / "falso.shp", shapefile.as_posix())
    # Simula uma assinatura contornada; o driver detectado é o real.
    monkeypatch.setattr(
        "territorio_vivo.ingestion.extract.SHAPEFILE_SIGNATURE",
        disguised.read_bytes()[:4],
    )

    with pytest.raises(ValueError, match="Driver inesperado.*OGR_VRT"):
        read_shapefile(disguised)
