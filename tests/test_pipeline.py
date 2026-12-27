"""Testes de integração do pipeline completo com dados sintéticos."""

import pandas as pd
import pytest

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
