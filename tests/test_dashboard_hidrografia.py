"""Dashboard (drenagem e água) sobre produtos sintéticos, sem depender de `data/`."""

import html
import json
import re
import shutil
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely as shp

from territorio_vivo.hidrografia.gold import build_gold
from territorio_vivo.hidrografia.io import geo_metadata
from territorio_vivo.mapbiomas_agua.pipeline import run_pipeline

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "dashboards" / "app.py"


def _write_geo(path, columns, shapes):
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table({**columns, "geometry": pa.array(shp.to_wkb(shapes), pa.binary())})
    pq.write_table(table.replace_schema_metadata(geo_metadata()), path)


@pytest.fixture
def project(tmp_path):
    """Duas TIs homônimas, a primeira com um buraco, e uma TI sem drenagem."""
    shutil.copytree(APP.parent, tmp_path / "dashboards", ignore=shutil.ignore_patterns("__pycache__"))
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


def _esquecer_modulos():
    """Os módulos da dashboard fixam a raiz ao serem importados; cada projeto de teste tem a sua."""
    for nome, modulo in list(sys.modules.items()):
        if "dashboards" in Path(getattr(modulo, "__file__", None) or "").parts:
            del sys.modules[nome]
    sys.path[:] = [p for p in sys.path if Path(p).name != "dashboards"]


def _run(project, pagina=None):
    _esquecer_modulos()
    app = AppTest.from_file(str(project / "dashboards" / APP.name), default_timeout=60).run()
    assert not app.exception
    return _ir(app, pagina) if pagina else app


def _ir(app, pagina):
    app.switch_page(f"paginas/{pagina}.py").run()
    assert not app.exception
    return app


def _visao(app, nome, valor):
    app.radio(key=f"filtro_{nome}").set_value(valor).run()
    assert not app.exception
    return app


def _ficha(app):
    """Pares (nome, valor) das fichas de identificação."""
    return [
        (html.unescape(nome), html.unescape(valor))
        for bloco in app.markdown
        for nome, valor in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", bloco.value)
    ]


def _notas(app):
    return " ".join(html.unescape(m.value) for m in app.markdown if 'class="tv-nota"' in m.value)


def _graficos(app):
    # Até o Streamlit 1.54 o AppTest nomeava o elemento como arrow_vega_lite_chart.
    return app.get("vega_lite_chart") or app.get("arrow_vega_lite_chart")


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
    outline, streams = _deck(_run(project, "territorios"))["layers"]
    assert len(outline["data"]) == 2  # limite externo e buraco
    rows = {(row["cotrecho"], row["nome"], row["ordem_strahler"]) for row in streams["data"]}
    assert rows == {("11", "Sem nome na fonte", "2"), ("12", "Rio Açu", "Sem informação")}
    assert len(streams["data"]) == 3  # o trecho 12 é dividido pelo buraco
    assert streams["data"][0]["path"] == [[0.1, 0.1], [0.1, 0.9]]


def test_foco_enquadra_o_trecho_inteiro_e_pode_ser_limpo(project):
    app = _run(project, "territorios")
    initial = _deck(app)["initialViewState"]
    _focus(app, " 11 ")
    deck = _deck(app)
    assert {row["cotrecho"] for row in deck["layers"][2]["data"]} == {"11"}
    view = deck["initialViewState"]
    assert (view["longitude"], view["latitude"]) == pytest.approx((0.1, 0.5))
    # O mapa tem 500 px de altura; no nível z, 360 graus ocupam 512 * 2**z px.
    assert 0.8 * 512 * 2 ** view["zoom"] / 360 < 500

    next(b for b in app.button if b.label == "Voltar ao enquadramento da TI").click().run()
    assert _deck(app)["initialViewState"] == initial
    assert len(_deck(app)["layers"]) == 2


@pytest.mark.parametrize(("code", "message"), [("13", "Não encontrei"), ("", "Informe")])
def test_foco_recusa_trecho_de_outra_ti_ou_vazio(project, code, message):
    app = _focus(_run(project, "territorios"), code)
    assert message in app.warning[0].value
    assert len(_deck(app)["layers"]) == 2


def test_comparacao_nao_empilha_tis_homonimas(project):
    app = _run(project, "comparacao_territorial")
    app.multiselect[0].set_value(_codigos(app.multiselect[0].options)[:2]).run()
    assert not app.exception
    chart = _graficos(app)[0].proto
    encoding = json.loads(chart.spec)["layer"][0]["encoding"]
    assert encoding["x"]["field"] == "extensao_km"
    assert encoding["x"]["title"] == "Extensão mapeada (km)"
    data = pa.ipc.open_stream(chart.datasets[0].data.data).read_all()
    assert set(data[encoding["y"]["field"]].to_pylist()) == {"101 · Buriti", "102 · Buriti"}


def test_ti_sem_drenagem(project):
    app = _run(project, "territorios")
    _selecionar(app, 2)
    assert _deck(app)["layers"][1]["data"] == []


def test_avisa_quando_indicadores_e_detalhe_divergem_apos_republicacao(project):
    app = _run(project, "territorios")
    assert not app.warning
    path = project / "data/gold/hidrografia/indicadores_hidrograficos.parquet"
    table = pq.read_table(path)
    column = table.schema.get_field_index("qtd_trechos")
    pq.write_table(table.set_column(column, "qtd_trechos", pa.array([9, 1, 0])), path)
    app.run()
    trechos = next(m for m in app.metric if m.label == "Trechos mapeados")
    assert trechos.value == "9"  # o cache não esconde o arquivo novo
    assert "divergem" in app.warning[0].value


@pytest.mark.parametrize("path", [
    "data/silver/hidrografia/relatorio_qualidade_hidrografia.json",
    "data/gold/hidrografia/hidrografia_territorial.parquet",
])
def test_arquivo_corrompido_gera_mensagem(project, path):
    (project / path).write_bytes(b"corrompido")
    app = _run(project, "territorios")
    assert "Não consegui ler" in app.error[0].value


def test_contagens_usam_separador_brasileiro(project):
    app = _run(project, "qualidade_dos_dados")
    assert "5.000" in {metric.value for metric in app.metric}
    assert any("3.126 feições" in text.value for text in app.markdown)


def _metricas(app):
    return {m.label: m.value for m in app.metric}


@pytest.fixture
def project_com_agua(project):
    """101: água cai pela metade. 102: parte de zero. 103: sem registro."""
    anos = range(1985, 2026)
    agua = pd.DataFrame({
        "codigo_ti": pd.array([c for c in ("101", "102") for _ in anos], dtype="string"),
        "ano": [a for _ in range(2) for a in anos],
        "area_agua_ha": [100.0 if a <= 1989 else 50.0 for a in anos]
        + [0.0 if a <= 1989 else 10.0 for a in anos],
    })
    silver_agua = project / "data/silver/mapbiomas/agua.parquet"
    silver_agua.parent.mkdir(parents=True)
    agua.to_parquet(silver_agua, index=False)
    run_pipeline(
        "gold",
        silver_path=silver_agua,
        hidrografia_path=project / "data/gold/hidrografia/indicadores_hidrograficos.parquet",
        gold_dir=project / "data/gold/agua",
    )
    return project


def _codigos(opcoes):
    """Os rótulos são "nome — código (UF)"; o valor dos seletores é o código."""
    return [rotulo.split(" — ")[1].split(" (")[0] for rotulo in opcoes]


def _selecionar(app, indice):
    selector = app.selectbox(key="filtro_ti")
    selector.set_value(_codigos(selector.options)[indice]).run()
    assert not app.exception


def test_sem_gold_de_agua_a_drenagem_continua_disponivel(project):
    app = _run(project)
    assert any("mapbiomas_agua" in info.value for info in app.info)
    assert "Trechos mapeados" in _metricas(_ir(app, "territorios"))


def test_agua_segue_a_ti_selecionada_e_distingue_ausencias(project_com_agua):
    app = _run(project_com_agua, "territorios")
    _visao(app, "territorio_tema", "Superfície de água")
    assert not app.warning
    assert _metricas(app)["Variação percentual"] == "-50,0%"

    _selecionar(app, 1)
    assert _metricas(app)["Variação percentual"] == "Não calculável"

    _selecionar(app, 2)
    assert "Variação percentual" not in _metricas(app)
    assert any("não significa superfície de água igual a zero" in i.value for i in app.info)


def test_mapa_de_agua_tem_tooltip_e_classes(project_com_agua):
    app = _visao(_run(project_com_agua, "recursos_hidricos"), "recursos_tema", "Superfície de água")
    chart = app.get("deck_gl_json_chart")[0].proto
    feicoes = json.loads(chart.json)["layers"][0]["data"]["features"]
    assert [f["properties"]["situacao"] for f in feicoes] == [
        "Redução", "Aumento", "Sem registro MapBiomas",
    ]
    # O frontend do Streamlit já consulta `properties`; o prefixo quebraria o tooltip.
    assert "properties." not in chart.tooltip


def test_tabelas_nao_expoem_nomes_tecnicos(project_com_agua):
    app = _run(project_com_agua)
    colunas = set()
    for pagina, chave in (("territorios", "territorio_tema"), ("comparacao_territorial", "comparacao_tema"),
                          ("recursos_hidricos", "recursos_tema")):
        _ir(app, pagina)
        for tema in ("Drenagem", "Superfície de água"):
            _visao(app, chave, tema)
            if pagina == "territorios" and tema == "Drenagem":
                app.toggle(key="filtro_trechos").set_value(True).run()
            colunas |= {c for tabela in app.dataframe for c in tabela.value.columns}
    assert colunas and not [c for c in colunas if "_" in c]


def test_comparacao_sobrevive_a_troca_de_ti(project_com_agua):
    app = _run(project_com_agua, "comparacao_territorial")
    app.multiselect[0].set_value(_codigos(app.multiselect[0].options)).run()
    _ir(app, "territorios")
    _selecionar(app, 1)
    _ir(app, "comparacao_territorial")
    assert len(app.multiselect[0].value) == 3


def test_avisa_quando_a_agua_esta_desatualizada(project_com_agua):
    path = project_com_agua / "data/gold/hidrografia/indicadores_hidrograficos.parquet"
    table = pq.read_table(path)
    column = table.schema.get_field_index("extensao_km")
    pq.write_table(table.set_column(column, "extensao_km", pa.array([1.0, 2.0, 3.0])), path)
    app = _run(project_com_agua)
    assert any("outra versão" in w.value for w in app.warning)
