"""Casos sintéticos com valores geodésicos e geometrias de referência."""

import geopandas as gpd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely as shp
from pyproj import CRS

from territorio_vivo.hidrografia.gold import _line_parts, build_gold
from territorio_vivo.hidrografia.io import geo_metadata
from territorio_vivo.quality.errors import QualityError


def _territories(path, polygons, *, epsg=4674, codes=None):
    table = pa.table({
        "codigo_ti": codes or [f"{i:03}" for i in range(len(polygons))],
        "nome_ti": [f"Terra {i}" for i in range(len(polygons))],
        "ufs": ["AM, PA"] * len(polygons),
        "area_calculada_ha": [200.0] * len(polygons),
        "geometry": pa.array(shp.to_wkb(polygons), type=pa.binary()),
    })
    pq.write_table(table.replace_schema_metadata(geo_metadata(epsg=epsg)), path)
    return path


def _silver(path, lines, *, epsg=4674, names=None, original=None, coast=()):
    n = len(lines)
    table = pa.table({
        "drn_pk": pa.array(range(100, 100 + n), pa.int64()),
        "cotrecho": pa.array(range(n), pa.int64()),
        "cocursodag": pa.array(["005"] * n, pa.string()),
        "cobacia": pa.array(["012"] * n, pa.string()),
        "nustrahler": pa.array([2] * n, pa.int32()),
        "dedominial": pa.array(["Linha de Costa" if i in coast else "Estadual" for i in range(n)], pa.string()),
        "dsversao": pa.array(["6"] * n, pa.string()),
        "noriocomp": pa.array(names or [None] * n, pa.string()),
        "nooriginal": pa.array(original or [None] * n, pa.string()),
        "is_coastline": pa.array([i in coast for i in range(n)], pa.bool_()),
        "geometry": pa.array(shp.to_wkb(lines), pa.binary()),
    })
    pq.write_table(table.replace_schema_metadata(geo_metadata(epsg=epsg)), path)
    return path


def test_gold_recorta_agrupa_e_mantem_universo(tmp_path):
    inside = shp.LineString([(0.1, 0.1), (0.4, 0.4)])
    crossing = shp.LineString([(-1, 0.3), (1.5, 0.3)])
    edge = shp.LineString([(0, 0), (0, 1)])
    touch = shp.LineString([(-1, -1), (0, 0)])
    land = _territories(tmp_path / "ti", [
        shp.box(0, 0, 1, 1), shp.box(0.5, 0, 2, 1), shp.box(5, 5, 6, 6),
    ])
    silver = _silver(
        tmp_path / "silver",
        [inside, crossing, edge, touch, shp.LineString([(5, 5), (6, 6)])],
        names=[" Rio Açu ", " ", None, "Toque", "Mar"],
        original=["Outro", "Rio Açu", " ", None, None],
        coast=[4],
    )
    metrics = build_gold(silver, land, tmp_path, batch_size=1)
    detail = gpd.read_parquet(tmp_path / "hidrografia_territorial.parquet")
    assert detail.crs.to_epsg() == 4674
    assert set(zip(detail.codigo_ti, detail.cotrecho)) == {("000", 0), ("000", 1), ("001", 1), ("000", 2)}
    assert len(detail) == metrics["pares_ti_trecho"] == 4
    assert metrics["linhas_de_costa_excluidas"] == 1
    assert metrics["tis_sem_drenagem"] == 1
    assert metrics["tis_com_drenagem_nomeada"] == 2
    assert set(detail.cobacia) == {"012"}
    clipped = shp.LineString([(0, 0.3), (1, 0.3)])
    first = detail[detail.codigo_ti == "000"].set_index("cotrecho")
    assert first.loc[1].geometry.equals(clipped)
    assert first.loc[0].geometry.equals(inside)
    assert first.loc[2].geometry.equals(edge)

    geod = CRS.from_epsg(4674).get_geod()
    named = (geod.geometry_length(inside) + geod.geometry_length(clipped)) / 1000
    total = named + geod.geometry_length(edge) / 1000
    rows = pq.read_table(tmp_path / "indicadores_hidrograficos.parquet").to_pylist()
    assert len(rows) == 3
    row, _, empty = rows
    assert row["ufs"] == "AM, PA"
    assert row["qtd_trechos"] == 3
    assert row["qtd_trechos_sem_nome"] == row["qtd_nomes_distintos"] == 1
    assert row["extensao_km"] == pytest.approx(total)
    assert row["densidade_km_por_km2"] == pytest.approx(total / 2)
    assert row["percentual_extensao_nomeada"] == pytest.approx(100 * named / total)
    assert row["percentual_trechos_nomeados"] == pytest.approx(200 / 3)
    assert empty["qtd_trechos"] == empty["extensao_km"] == 0
    assert empty["percentual_extensao_nomeada"] is empty["percentual_trechos_nomeados"] is None
    assert empty["status_hidrografia"] == "SEM_DRENAGEM_MAPEADA"
    labels = pq.read_table(tmp_path / "nomenclaturas_hidrograficas.parquet").to_pylist()
    assert len(labels) == 2
    assert labels[0] == {
        "codigo_ti": "000", "nome_hidrografico": "Rio Açu",
        "qtd_trechos": 2, "extensao_km": pytest.approx(named),
    }


def test_gold_remove_pontos_de_colecoes(tmp_path):
    land = _territories(tmp_path / "ti", [shp.box(0, 0, 1, 1)])
    mixed = shp.LineString([(-1, 0.5), (1.1, 0.5), (1, 1), (2, 2)])
    silver = _silver(tmp_path / "silver", [mixed])
    build_gold(silver, land, tmp_path)
    detail = gpd.read_parquet(tmp_path / "hidrografia_territorial.parquet")
    expected = shp.LineString([(0, 0.5), (1, 0.5)])
    assert detail.geometry[0].equals(expected)
    assert detail.geometry[0].geom_type == "LineString"
    nested = shp.GeometryCollection([shp.Point(1, 1), shp.GeometryCollection([shp.MultiLineString([expected])])])
    assert list(_line_parts(nested)) == [expected]
    row = pq.read_table(tmp_path / "indicadores_hidrograficos.parquet").to_pylist()[0]
    assert row["percentual_extensao_nomeada"] == row["percentual_trechos_nomeados"] == 0.0
    assert row["status_hidrografia"] == "COM_DRENAGEM_MAPEADA"


@pytest.mark.parametrize("coast", [(), (0,)])
def test_gold_sem_intersecoes_lineares(tmp_path, coast):
    land = _territories(tmp_path / "ti", [shp.box(0, 0, 1, 1)])
    line = shp.LineString([(0, 0), (1, 1)]) if coast else shp.LineString([(-1, 0), (0, 0)])
    silver = _silver(tmp_path / "silver", [line], coast=coast)
    metrics = build_gold(silver, land, tmp_path)
    assert metrics["tis_sem_drenagem"] == 1
    assert metrics["pares_ti_trecho"] == metrics["pares_ti_nome"] == 0
    assert gpd.read_parquet(tmp_path / "hidrografia_territorial.parquet").empty
    assert not pq.read_table(tmp_path / "nomenclaturas_hidrograficas.parquet").num_rows
    table = pq.read_table(tmp_path / "indicadores_hidrograficos.parquet")
    assert b"geo" not in (table.schema.metadata or {})
    assert table["percentual_trechos_nomeados"].type == pa.float64()
    assert table["percentual_extensao_nomeada"].to_pylist() == [None]


def test_gold_multilinha_em_ti_com_buraco(tmp_path):
    polygon = shp.box(0, 0, 3, 3).difference(shp.box(1, 1, 2, 2))
    land = _territories(tmp_path / "ti", [polygon])
    silver = _silver(tmp_path / "silver", [shp.LineString([(-1, 1.5), (4, 1.5)])])
    build_gold(silver, land, tmp_path)
    detail = gpd.read_parquet(tmp_path / "hidrografia_territorial.parquet")
    expected = shp.MultiLineString([[(0, 1.5), (1, 1.5)], [(2, 1.5), (3, 1.5)]])
    assert len(detail) == 1 and detail.geometry[0].equals(expected)
    assert detail.comprimento_km[0] == pytest.approx(CRS.from_epsg(4674).get_geod().geometry_length(expected) / 1000)


def test_gold_recusa_crs_errado_insumos_vazios_e_ti_duplicada(tmp_path):
    polygon = shp.box(0, 0, 1, 1)
    silver = _silver(tmp_path / "silver", [shp.LineString([(0, 0), (1, 1)])])
    land = _territories(tmp_path / "ti", [polygon], epsg=4326)
    with pytest.raises(QualityError, match="4674"):
        build_gold(silver, land, tmp_path)
    _territories(land, [polygon, polygon], codes=["001", "001"])
    with pytest.raises(QualityError, match="codigo_ti"):
        build_gold(silver, land, tmp_path)
    _territories(land, [])
    with pytest.raises(QualityError, match="vazio"):
        build_gold(silver, land, tmp_path)
    _territories(land, [polygon])
    _silver(silver, [])
    with pytest.raises(QualityError, match="vazio"):
        build_gold(silver, land, tmp_path)


def test_gold_falha_no_segundo_lote_preserva_publicacao(tmp_path):
    land = _territories(tmp_path / "ti", [shp.box(0, 0, 1, 1)])
    silver = _silver(tmp_path / "silver", [shp.LineString([(0, 0), (1, 1)]), None])
    outputs = ["hidrografia_territorial", "indicadores_hidrograficos", "nomenclaturas_hidrograficas"]
    paths = [tmp_path / f"{name}.parquet" for name in outputs]
    for path in paths:
        path.write_bytes(b"anterior")
    with pytest.raises(QualityError, match="geometria"):
        build_gold(silver, land, tmp_path, batch_size=1)
    assert all(path.read_bytes() == b"anterior" for path in paths)
    assert set(tmp_path.iterdir()) == {land, silver, *paths}


@pytest.mark.parametrize("link", ["hardlink_to", "symlink_to"])
def test_gold_nunca_sobrescreve_insumo(tmp_path, link):
    land = _territories(tmp_path / "ti", [shp.box(0, 0, 1, 1)])
    silver = _silver(tmp_path / "silver", [shp.LineString([(0, 0), (1, 1)])])
    target = tmp_path / "indicadores_hidrograficos.parquet"
    try:
        getattr(target, link)(land)
    except OSError as error:
        pytest.skip(f"Links indisponíveis neste ambiente: {error}")
    with pytest.raises(ValueError, match="Destino"):
        build_gold(silver, land, tmp_path)
    assert target.samefile(land)


@pytest.mark.parametrize("bad", [shp.Point(0, 0), shp.LineString([(0, 0), (0, 0)])])
def test_gold_rejeita_geometria_nao_linear_ou_invalida(tmp_path, bad):
    land = _territories(tmp_path / "ti", [shp.box(0, 0, 1, 1)])
    silver = _silver(tmp_path / "silver", [bad])
    with pytest.raises(QualityError, match="geometria"):
        build_gold(silver, land, tmp_path)


def test_gold_todas_as_668_tis_sinteticas(tmp_path, caplog):
    size = 668
    land = tmp_path / "ti.parquet"
    gpd.GeoDataFrame({
        "codigo_ti": [f"{i:04}" for i in range(size)],
        "nome_ti": [f"TI {i}" for i in range(size)],
        "ufs": ["AM"] * size,
        "area_calculada_ha": [100.0] * size,
    }, geometry=[shp.box(i / 100, 0, (i + 1) / 100, 1) for i in range(size)], crs=4674).to_parquet(land)
    silver = _silver(tmp_path / "silver", [shp.LineString([(0.001, 0.5), (0.009, 0.5)])])
    with caplog.at_level("INFO"):
        metrics = build_gold(silver, land, tmp_path)
    assert "1/1 trechos" in caplog.text
    assert metrics["terras_indigenas"] == size
    assert metrics["tis_sem_drenagem"] == size - 1
    summary = pq.read_table(tmp_path / "indicadores_hidrograficos.parquet")
    assert summary["codigo_ti"].to_pylist() == [f"{i:04}" for i in range(size)]
