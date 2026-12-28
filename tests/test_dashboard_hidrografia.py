"""Dashboard executada sobre produtos sintéticos, sem depender de `data/`."""

import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely as shp

from territorio_vivo.hidrografia.gold import build_gold
from territorio_vivo.hidrografia.io import geo_metadata

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "dashboards" / "app_hidrografia.py"


def _write_geo(path, columns, shapes):
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table({**columns, "geometry": pa.array(shp.to_wkb(shapes), pa.binary())})
    pq.write_table(table.replace_schema_metadata(geo_metadata()), path)


@pytest.fixture
def project(tmp_path):
    """Duas TIs homônimas, a primeira com um buraco, e uma TI sem drenagem."""
    (tmp_path / "dashboards").mkdir()
    shutil.copy(APP, tmp_path / "dashboards")
    land = tmp_path / "data/silver/territorio/terras_indigenas.parquet"
    _write_geo(land, {
        "codigo_ti": ["101", "102", "103"],
        "nome_ti": ["Buriti", "Buriti", "Vazia"],
        "ufs": ["MS"] * 3,
        "area_calculada_ha": [200.0] * 3,
    }, [
        shp.box(0, 0, 1, 1).difference(shp.box(0.4, 0.4, 0.6, 0.6)),
        shp.box(2, 0, 3, 1),
        shp.box(5, 5, 6, 6),
    ])
    lines = [
        shp.LineString([(0.1, 0.1), (0.1, 0.9)]),
        shp.LineString([(0, 0.5), (1, 0.5)]),
        shp.LineString([(2, 0.5), (3, 0.5)]),
    ]
    silver = tmp_path / "data/silver/hidrografia/trechos_drenagem.parquet"
    _write_geo(silver, {
        "drn_pk": pa.array([1, 2, 3], pa.int64()),
        "cotrecho": pa.array([11, 12, 13], pa.int64()),
        "cocursodag": ["001"] * 3,
        "cobacia": ["0011"] * 3,
        "nustrahler": pa.array([2, None, 1], pa.int32()),
        "dedominial": ["Estadual"] * 3,
        "dsversao": ["6"] * 3,
        "noriocomp": pa.array([None, "Rio Açu", None], pa.string()),
        "nooriginal": pa.array([None] * 3, pa.string()),
        "is_coastline": [False] * 3,
    }, lines)
    build_gold(silver, land, tmp_path / "data/gold/hidrografia")
    silver.with_name("relatorio_qualidade_hidrografia.json").write_text(json.dumps({
        "qualidade": {"rows": 5000, "missing_names": 1000, "coastline_rows": 3126, "warnings": []},
    }), encoding="utf-8")
    return tmp_path


def _run(project):
    app = AppTest.from_file(str(project / "dashboards" / APP.name), default_timeout=60).run()
    assert not app.exception
    return app


def _deck(app):
    def invalid(token):
        raise AssertionError(f"JSON inválido para o navegador: {token}")

    return json.loads(app.get("deck_gl_json_chart")[0].proto.json, parse_constant=invalid)


def _focus(app, code):
    app.text_input[0].set_value(code)
    app.button[0].click().run()
    assert not app.exception
    return app


def test_mapa_descreve_trechos_e_contorno_completo(project):
    outline, streams = _deck(_run(project))["layers"]
    assert len(outline["data"]) == 2  # limite externo e buraco
    rows = {(row["cotrecho"], row["nome"], row["ordem_strahler"]) for row in streams["data"]}
    assert rows == {("11", "Sem nome na fonte", "2"), ("12", "Rio Açu", "Sem informação")}
    assert len(streams["data"]) == 3  # o trecho 12 é dividido pelo buraco
    assert streams["data"][0]["path"] == [[0.1, 0.1], [0.1, 0.9]]


def test_foco_enquadra_o_trecho_inteiro_e_pode_ser_limpo(project):
    app = _run(project)
    initial = _deck(app)["initialViewState"]
    _focus(app, " 11 ")
    deck = _deck(app)
    assert {row["cotrecho"] for row in deck["layers"][2]["data"]} == {"11"}
    view = deck["initialViewState"]
    assert (view["longitude"], view["latitude"]) == pytest.approx((0.1, 0.5))
    # O mapa tem 500 px de altura; no nível z, 360 graus ocupam 512 * 2**z px.
    assert 0.8 * 512 * 2 ** view["zoom"] / 360 < 500

    next(b for b in app.button if b.label == "Limpar aproximação").click().run()
    assert _deck(app)["initialViewState"] == initial
    assert len(_deck(app)["layers"]) == 2


@pytest.mark.parametrize(("code", "message"), [("13", "Não encontrei"), ("", "Informe")])
def test_foco_recusa_trecho_de_outra_ti_ou_vazio(project, code, message):
    app = _focus(_run(project), code)
    assert message in app.warning[0].value
    assert len(_deck(app)["layers"]) == 2


def test_comparacao_nao_empilha_tis_homonimas(project):
    app = _run(project)
    app.multiselect[0].set_value(app.multiselect[0].options[:2]).run()
    assert not app.exception
    chart = app.get("vega_lite_chart")[0].proto
    encoding = json.loads(chart.spec)["encoding"]
    assert encoding["x"]["field"] == "extensao_km"
    assert encoding["x"]["title"] == "Extensão mapeada (km)"
    data = pa.ipc.open_stream(chart.datasets[0].data.data).read_all()
    assert set(data[encoding["y"]["field"]].to_pylist()) == {"101 · Buriti", "102 · Buriti"}


def test_ti_sem_drenagem(project):
    app = _run(project)
    selector = app.sidebar.selectbox[0]
    selector.set_value(selector.options[2]).run()
    assert not app.exception
    assert _deck(app)["layers"][1]["data"] == []


def test_avisa_quando_indicadores_e_detalhe_divergem_apos_republicacao(project):
    app = _run(project)
    assert not app.warning
    path = project / "data/gold/hidrografia/indicadores_hidrograficos.parquet"
    table = pq.read_table(path)
    column = table.schema.get_field_index("qtd_trechos")
    pq.write_table(table.set_column(column, "qtd_trechos", pa.array([9, 1, 0])), path)
    app.run()
    assert app.metric[0].value == "9"  # o cache não esconde o arquivo novo
    assert "divergem" in app.warning[0].value


@pytest.mark.parametrize("path", [
    "data/silver/hidrografia/relatorio_qualidade_hidrografia.json",
    "data/gold/hidrografia/hidrografia_territorial.parquet",
])
def test_arquivo_corrompido_gera_mensagem(project, path):
    (project / path).write_bytes(b"corrompido")
    app = _run(project)
    assert "Não consegui ler" in app.error[0].value


def test_contagens_usam_separador_brasileiro(project):
    app = _run(project)
    assert "5.000" in {metric.value for metric in app.metric}
    assert any("3.126 feições" in text.value for text in app.markdown)
