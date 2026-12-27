"""Testes de armazenamento e round-trip, com arquivos temporários."""

import pytest
from geopandas.testing import assert_geodataframe_equal

from territorio_vivo.processing.transform import transform_terras_indigenas
from territorio_vivo.storage.geoparquet import read_geoparquet, write_geoparquet


def test_geoparquet_roundtrip(raw_tis, tmp_path):
    source = transform_terras_indigenas(raw_tis)
    path = tmp_path / "silver" / "terras.parquet"
    assert write_geoparquet(source, path) == path
    restored = read_geoparquet(path)
    assert_geodataframe_equal(source, restored, check_dtype=True, check_crs=True)


def test_failed_write_preserves_existing_file(raw_tis, tmp_path, monkeypatch):
    source = transform_terras_indigenas(raw_tis)
    path = write_geoparquet(source, tmp_path / "terras.parquet")
    old = path.read_bytes()

    def fail(*args, **kwargs):
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(type(source), "to_parquet", fail)
    with pytest.raises(RuntimeError, match="falha simulada"):
        write_geoparquet(source, path)

    assert path.read_bytes() == old
    assert not list(tmp_path.glob(".tmp-*"))


def test_failed_roundtrip_preserves_existing_file(raw_tis, tmp_path, monkeypatch):
    source = transform_terras_indigenas(raw_tis)
    path = write_geoparquet(source, tmp_path / "terras.parquet")
    old = path.read_bytes()
    from territorio_vivo.storage import geoparquet
    monkeypatch.setattr(geoparquet, "read_geoparquet", lambda path: source.iloc[:-1])
    with pytest.raises(AssertionError):
        write_geoparquet(source, path)
    assert path.read_bytes() == old
    assert not list(tmp_path.glob(".tmp-*"))
