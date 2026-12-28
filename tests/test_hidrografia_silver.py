"""Contratos da Silver BHO6 com pequenos GeoPackages locais."""

import json

import geopandas as gpd
import pyarrow as pa
import pyarrow.parquet as pq
import pyogrio
import pytest
from shapely.geometry import LineString, Point

from territorio_vivo.hidrografia.io import QualityError
from territorio_vivo.hidrografia.silver import DEFAULT_LAYER, build_silver


@pytest.fixture
def trechos():
    return gpd.GeoDataFrame(
        {
            "drn_pk": [1001, 1002, 1003],
            "cotrecho": [100, 101, 102],
            "cocursodag": [" 00010000 ", "0102", None],
            "cobacia": ["01234", "00112", "NULL"],
            "nucomptrec": [1.25, 2.0, 0.5],
            "noriocomp": [" Rio Doce ", "NULL", ""],
            "nooriginal": [None, "Ribeirão", "  null "],
            "nustrahler": [1, 2, None],
            "dedominial": ["Estadual", "União", " Linha de CoSTA "],
            "dsversao": ["6.2.4"] * 3,
            "noorigem": [600, 601, 602],
        },
        geometry=[LineString([(-48, -15), (-47.99, -15)])] * 3,
        crs=4674,
    )


def _write(frame, path, **kwargs):
    pyogrio.write_dataframe(frame, path, layer=DEFAULT_LAYER, **kwargs)
    return path


@pytest.mark.parametrize("fid", ["drn_pk", "fid"])
def test_normaliza_e_preserva_fid_geometria_e_codigos(tmp_path, trechos, fid):
    source = _write(trechos, tmp_path / "bho.gpkg", layer_options={"FID": fid})
    output = tmp_path / "silver" / "trechos.parquet"
    report = build_silver(source, output, batch_size=1)
    assert report["source_rows"] == report["rows"] == 3
    assert report["missing_names"] == report["missing_cobacia"] == 1
    assert report["missing_cocursodag"] == report["missing_nustrahler"] == 1
    assert report["length_km"] == 3.75
    assert report["coastline_rows"] == 1
    assert report["inland_rows"] == 2
    assert report["inland_length_km"] == 3.25
    assert report["warnings"]
    json.dumps(report, allow_nan=False)
    table = pq.read_table(output)
    assert table["drn_pk"].to_pylist() == [1001, 1002, 1003]
    assert table["cotrecho"].type == pa.int64()
    assert table["cocursodag"].to_pylist() == ["00010000", "0102", None]
    assert table["cobacia"].to_pylist() == ["01234", "00112", None]
    assert table["noriocomp"].to_pylist() == ["Rio Doce", None, None]
    assert table["nooriginal"].to_pylist() == [None, "Ribeirão", None]
    assert table["is_coastline"].to_pylist() == [False, False, True]
    assert table["noorigem"].to_pylist() == [600, 601, 602]
    assert pq.read_metadata(output).row_group(0).column(0).compression == "ZSTD"
    restored = gpd.read_parquet(output)
    assert restored.crs.to_epsg() == 4674
    assert restored.geometry.geom_equals_exact(trechos.geometry, tolerance=0).all()


@pytest.mark.parametrize("field", ["drn_pk", "cotrecho"])
def test_duplicata_entre_lotes_preserva_versao_anterior(tmp_path, trechos, field):
    trechos.loc[2, field] = trechos.loc[0, field]
    source = _write(trechos, tmp_path / "bho.gpkg")
    output = tmp_path / "destino.parquet"
    output.write_bytes(b"anterior")
    with pytest.raises(QualityError, match=f"{field} duplicado"):
        build_silver(source, output, batch_size=2)
    assert output.read_bytes() == b"anterior"
    assert set(tmp_path.iterdir()) == {source, output}


@pytest.mark.parametrize("length", [0, -1, float("inf"), None])
def test_comprimento_invalido(tmp_path, trechos, length):
    trechos.loc[2, "nucomptrec"] = length
    with pytest.raises(QualityError, match="nucomptrec"):
        build_silver(_write(trechos, tmp_path / "bho.gpkg"), tmp_path / "destino.parquet")


@pytest.mark.parametrize("geom", [Point(-48, -15), None, LineString(), LineString([(0, 0)] * 2)])
def test_geometria_invalida(tmp_path, trechos, geom):
    trechos.loc[2, "geometry"] = geom
    with pytest.raises(QualityError, match="Geometria|geometry"):
        build_silver(_write(trechos, tmp_path / "bho.gpkg"), tmp_path / "destino.parquet")


def test_nomes_opcionais(tmp_path, trechos):
    frame = trechos.drop(columns=["noriocomp", "nooriginal", "dsversao", "nustrahler"])
    report = build_silver(_write(frame, tmp_path / "bho.gpkg"), tmp_path / "destino.parquet")
    assert report["missing_names"] == len(trechos)
    assert report["warnings"]
    assert pq.read_table(tmp_path / "destino.parquet")["nooriginal"].null_count == len(trechos)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda frame: frame.to_crs(4326), "EPSG:4674"),
        (lambda frame: frame.drop(columns=["cotrecho"]), "cotrecho"),
        (lambda frame: frame.assign(cobacia=[12, 123, 1234]), "cobacia"),
        (lambda frame: frame.iloc[:0], "vazia"),
    ],
)
def test_rejeita_insumos_fora_do_contrato(tmp_path, trechos, change, message):
    source = _write(change(trechos), tmp_path / "bho.gpkg")
    output = tmp_path / "destino.parquet"
    with pytest.raises(QualityError, match=message):
        build_silver(source, output)
    assert not output.exists()


@pytest.mark.parametrize("kind", ["mesmo", "hardlink", "symlink", "symlink_externo", "pendente"])
def test_destino_protegido(tmp_path, trechos, kind):
    source = _write(trechos, tmp_path / "bho.gpkg")
    before = source.read_bytes()
    output = tmp_path / "destino.parquet"
    external = tmp_path / "anterior.parquet"
    external.write_bytes(b"anterior")
    try:
        if kind == "mesmo":
            output = source
        elif kind == "hardlink":
            output.hardlink_to(source)
        else:
            targets = {"symlink": source, "symlink_externo": external, "pendente": tmp_path / "nada"}
            output.symlink_to(targets[kind])
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"Links indisponíveis neste sistema: {exc}")
    with pytest.raises(ValueError, match="Destino"):
        build_silver(source, output)
    assert source.read_bytes() == before
    assert external.read_bytes() == b"anterior"
    if kind in {"mesmo", "hardlink"}:
        assert output.samefile(source)
    else:
        assert output.is_symlink()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_protege_arquivos_auxiliares_sqlite(tmp_path, trechos, suffix):
    source = _write(trechos, tmp_path / "bho.gpkg")
    sidecar = tmp_path / ("bho.gpkg" + suffix)
    with pytest.raises(ValueError, match="auxiliar"):
        build_silver(source, sidecar)
    assert not sidecar.exists()
    sidecar.write_bytes(b"reservado")
    with pytest.raises(ValueError, match="auxiliar"):
        build_silver(source, sidecar)
    assert sidecar.read_bytes() == b"reservado"
