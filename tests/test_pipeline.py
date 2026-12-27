"""Testes de integração do pipeline completo com dados sintéticos."""

import hashlib
import os

import pandas as pd
import pytest

from territorio_vivo import pipeline
from territorio_vivo.config import TI_RAW_PATH
from territorio_vivo.pipeline import run_pipeline
from territorio_vivo.quality.gate import QualityGateError
from territorio_vivo.storage.geoparquet import read_geoparquet


def write_raw(raw_tis, tmp_path):
    """Simula um Shapefile recebido sem depender de dados externos."""
    path = tmp_path / "raw.shp"
    raw_tis.to_file(path, engine="pyogrio", encoding="Windows-1252", index=False)
    return path


def test_pipeline_end_to_end(raw_tis, tmp_path):
    raw = write_raw(raw_tis, tmp_path)
    output = tmp_path / "silver" / "terras.parquet"
    result = run_pipeline(raw, output)
    assert result["registros"] == 3
    assert result["colunas"] == 32
    assert result["qualidade"] == {
        "total_rules": 8, "PASS": 6, "WARNING": 2, "FAIL": 0, "NOT_EVALUATED": 0,
    }
    assert output.is_file()
    assert read_geoparquet(output).crs.to_epsg() == 4674
    report = pd.read_csv(result["report_path"])
    assert len(report) == 8


def test_quality_gate_blocks_silver(raw_tis, tmp_path):
    raw_tis.loc[1, "terrai_cod"] = raw_tis.loc[0, "terrai_cod"]
    raw = write_raw(raw_tis, tmp_path)
    output = tmp_path / "silver" / "terras.parquet"
    report = tmp_path / "quality.csv"
    with pytest.raises(QualityGateError):
        run_pipeline(raw, output, report_path=report)
    assert not output.exists()
    assert report.exists()
    assert "FAIL" in pd.read_csv(report)["status"].tolist()


def test_failed_gate_preserves_existing_silver(raw_tis, tmp_path):
    output = tmp_path / "terras.parquet"
    raw = write_raw(raw_tis, tmp_path)
    run_pipeline(raw, output)
    previous = output.read_bytes()
    raw_tis.loc[1, "terrai_cod"] = raw_tis.loc[0, "terrai_cod"]
    write_raw(raw_tis, tmp_path)
    with pytest.raises(QualityGateError):
        run_pipeline(raw, output)
    assert output.read_bytes() == previous


def test_missing_source_does_not_create_silver(tmp_path):
    output = tmp_path / "terras.parquet"
    with pytest.raises(FileNotFoundError):
        run_pipeline(tmp_path / "ausente.shp", output)
    assert not output.exists()


def test_rejects_conflicting_paths(raw_tis, tmp_path):
    raw = write_raw(raw_tis, tmp_path)
    with pytest.raises(ValueError, match="distintos"):
        run_pipeline(raw, raw)


def source_hashes(raw_path):
    """Calcula o hash de cada componente do Shapefile."""
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in raw_path.parent.glob(f"{raw_path.stem}.*")
    }


@pytest.mark.parametrize("destination", ["silver", "report"])
@pytest.mark.parametrize(
    "name", ["raw.dbf", "raw.shx", "raw.prj", "raw.cpg", "raw.qix", "raw.shp.xml", "RAW.DBF"],
)
def test_destination_cannot_overwrite_source(raw_tis, tmp_path, destination, name):
    """Protege componentes existentes e nomes reservados ao Shapefile."""
    raw = write_raw(raw_tis, tmp_path)
    before = source_hashes(raw)
    paths = {"silver": tmp_path / "terras.parquet", "report": tmp_path / "quality.csv"}
    paths[destination] = tmp_path / name

    with pytest.raises(ValueError, match="sobrescreveria"):
        run_pipeline(raw, paths["silver"], report_path=paths["report"])

    assert source_hashes(raw) == before


def test_source_is_protected_through_relative_paths(raw_tis, tmp_path, monkeypatch):
    """Resolve segmentos relativos antes de comparar os caminhos."""
    raw = write_raw(raw_tis, tmp_path)
    before = source_hashes(raw)
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")

    with pytest.raises(ValueError, match="sobrescreveria"):
        run_pipeline(raw, tmp_path / "terras.parquet", report_path="../sub/../raw.dbf")

    assert source_hashes(raw) == before


@pytest.mark.parametrize("link", [os.link, os.symlink])
def test_source_is_protected_through_links(raw_tis, tmp_path, link):
    """Reconhece links em outra pasta que apontam para a fonte."""
    raw = write_raw(raw_tis, tmp_path)
    before = source_hashes(raw)
    alias = tmp_path / "saida" / "quality.csv"
    alias.parent.mkdir()
    try:
        link(raw.with_suffix(".dbf"), alias)
    except OSError as error:
        pytest.skip(f"Links indisponíveis neste ambiente: {error}")

    with pytest.raises(ValueError, match="sobrescreveria"):
        run_pipeline(raw, tmp_path / "terras.parquet", report_path=alias)

    assert source_hashes(raw) == before


def test_similar_name_beside_source_is_allowed(raw_tis, tmp_path):
    """Não bloqueia nomes parecidos que não pertencem ao Shapefile."""
    raw = write_raw(raw_tis, tmp_path)
    before = source_hashes(raw)

    result = run_pipeline(raw, tmp_path / "raw_silver.parquet")

    assert result["registros"] == 3
    assert source_hashes(raw) == before


def test_disguised_source_preserves_existing_silver(raw_tis, tmp_path):
    """Um VRT com extensão .shp não substitui uma Silver válida."""
    raw = write_raw(raw_tis, tmp_path)
    output = tmp_path / "terras.parquet"
    run_pipeline(raw, output)
    previous = output.read_bytes()
    disguised = tmp_path / "falso.shp"
    disguised.write_text(
        '<OGRVRTDataSource><OGRVRTLayer name="raw">'
        f"<SrcDataSource>{raw.as_posix()}</SrcDataSource>"
        "</OGRVRTLayer></OGRVRTDataSource>"
    )

    with pytest.raises(ValueError, match="não é um Shapefile"):
        run_pipeline(disguised, output)

    assert output.read_bytes() == previous


def test_incomplete_profile_preserves_existing_silver(raw_tis, tmp_path, monkeypatch):
    """Um relatório sem todas as regras não autoriza a persistência."""
    raw = write_raw(raw_tis, tmp_path)
    output = tmp_path / "terras.parquet"
    run_pipeline(raw, output)
    previous = output.read_bytes()
    complete = pipeline.validate_terras_indigenas
    monkeypatch.setattr(
        pipeline, "validate_terras_indigenas", lambda gdf: complete(gdf).iloc[:-1]
    )

    with pytest.raises(QualityGateError):
        run_pipeline(raw, output)

    assert output.read_bytes() == previous


@pytest.mark.skipif(not TI_RAW_PATH.is_file(), reason="base pública da Funai ausente")
def test_public_source_is_processed(tmp_path):
    """Processa a base real, quando disponível, sem modificá-la."""
    before = source_hashes(TI_RAW_PATH)

    result = run_pipeline(TI_RAW_PATH, tmp_path / "terras.parquet")

    assert result["registros"] > 0
    assert result["colunas"] == 32
    assert result["qualidade"]["FAIL"] == 0
    assert source_hashes(TI_RAW_PATH) == before
