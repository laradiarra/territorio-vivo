"""PoC 003 com planilha e territórios sintéticos, sem depender de `data/`."""

import json

import pandas as pd
import pytest

from territorio_vivo.mapbiomas_agua import gold, silver
from territorio_vivo.mapbiomas_agua.contrato import (
    ABA, ANOS, GOLD_REPORT, INDICADORES_FILE, SERIE_FILE, SILVER_REPORT,
)
from territorio_vivo.mapbiomas_agua.pipeline import run_pipeline


def _planilha(*areas_por_ti: dict[int, float]) -> pd.DataFrame:
    """Uma linha larga por TI; `areas` define valores por ano (padrão zero)."""
    return pd.DataFrame([
        {
            "CATEGORY_NAME": "Terras Indígenas",
            "TERRITORY_NAME": f"Terra {codigo}",
            "GEOCODE": codigo,
            "CLASS_ID": 1,
            "CLASS_NAME": "Água",
            **{f"y{ano}": areas.get(ano, 0.0) for ano in ANOS},
        }
        for codigo, areas in zip((101, 102), areas_por_ti)
    ])


def _serie(inicio: float, meio: float, fim: float) -> dict[int, float]:
    return {ano: inicio if ano <= 1989 else fim if ano >= 2021 else meio for ano in ANOS}


@pytest.fixture
def insumos(tmp_path):
    """101: água cai de 100 para 50 ha. 102: parte de zero. 103: sem registro."""
    raw = tmp_path / "raw" / "agua.xlsx"
    raw.parent.mkdir()
    _planilha(_serie(100, 80, 50), _serie(0, 0, 10)).to_excel(raw, sheet_name=ABA, index=False)

    hidro = tmp_path / "hidro" / "indicadores.parquet"
    hidro.parent.mkdir()
    pd.DataFrame({
        "codigo_ti": ["101", "102", "103"],
        "nome_ti": ["A", "B", "C"],
        "ufs": ["AM"] * 3,
        "area_calculada_ha": [1000.0, 200.0, 300.0],
        "extensao_km": [1.0, 0.0, 2.0],
    }).to_parquet(hidro, index=False)
    return {
        "raw_path": raw,
        "silver_path": tmp_path / "silver" / "agua.parquet",
        "hidrografia_path": hidro,
        "gold_dir": tmp_path / "gold",
    }


def _saidas(insumos):
    silver_path, gold_dir = insumos["silver_path"], insumos["gold_dir"]
    return [silver_path, silver_path.with_name(SILVER_REPORT)] + [
        gold_dir / n for n in (SERIE_FILE, INDICADORES_FILE, GOLD_REPORT)
    ]


def test_silver_converte_planilha_em_serie_tipada(insumos):
    run_pipeline("silver", **insumos)
    tabela = pd.read_parquet(insumos["silver_path"])

    assert len(tabela) == 2 * len(ANOS)
    assert not tabela.duplicated(["codigo_ti", "ano"]).any()
    assert tabela["codigo_ti"].dtype == "string"
    assert tabela["ano"].dtype == "int16"
    assert not insumos["gold_dir"].exists()


def test_indicadores_distinguem_zero_de_sem_registro(insumos):
    run_pipeline(**insumos)
    tabela = pd.read_parquet(insumos["gold_dir"] / INDICADORES_FILE).set_index("codigo_ti")

    a, b, c = (tabela.loc[x] for x in ("101", "102", "103"))
    assert (a.media_1985_1989_ha, a.media_2021_2025_ha) == (100, 50)
    assert (a.variacao_ha, a.variacao_pct) == (-50, -50)
    assert a.area_agua_2025_km2 == pytest.approx(0.5)
    assert a.pct_area_com_agua_2025 == pytest.approx(5)
    # Base zero: variação absoluta existe, percentual não.
    assert b.variacao_ha == 10 and pd.isna(b.variacao_pct)
    # Sem registro: nulo, nunca zero.
    assert c.status_mapbiomas == "SEM_REGISTRO"
    assert pd.isna(c.area_agua_2025_ha) and pd.isna(c.variacao_ha) and pd.isna(c.anos_observados)


def test_serie_mantem_universo_e_tipos(insumos):
    run_pipeline(**insumos)
    serie = pd.read_parquet(insumos["gold_dir"] / SERIE_FILE)

    assert len(serie) == 3 * len(ANOS)
    assert str(serie["classe_id"].dtype) == "Int16"
    assert serie.loc[serie.codigo_ti.eq("103"), "area_agua_ha"].isna().all()
    assert serie.loc[serie.codigo_ti.eq("102") & serie.ano.eq(1985), "area_agua_ha"].item() == 0


def test_relatorios_conferem_com_os_arquivos(insumos):
    resultado = run_pipeline(**insumos)
    silver_report = json.loads(insumos["silver_path"].with_name(SILVER_REPORT).read_text(encoding="utf-8"))
    gold_report = json.loads((insumos["gold_dir"] / GOLD_REPORT).read_text(encoding="utf-8"))

    assert silver_report["run_id"] == gold_report["run_id"] == resultado["run_id"]
    assert silver_report["registros_silver"] == len(pd.read_parquet(insumos["silver_path"]))
    assert gold_report["registros_anuais"] == len(pd.read_parquet(insumos["gold_dir"] / SERIE_FILE))
    assert gold_report["tis_sem_registro"] == 1
    assert all(len(fonte["sha256"]) == 64 for fonte in gold_report["fontes"])


def test_reexecucao_e_idempotente(insumos):
    run_pipeline(**insumos)
    tabelas = [p for p in _saidas(insumos) if p.suffix == ".parquet"]
    antes = [pd.read_parquet(p) for p in tabelas]
    run_pipeline(**insumos)
    for anterior, caminho in zip(antes, tabelas):
        pd.testing.assert_frame_equal(anterior, pd.read_parquet(caminho))


def test_gold_pode_ser_reexecutada_sem_raw(insumos):
    run_pipeline("silver", **insumos)
    insumos["raw_path"].unlink()
    resultado = run_pipeline("gold", **insumos)
    assert resultado["territorios"] == 3 and "silver" not in resultado


def test_falha_na_gold_preserva_todas_as_saidas(insumos, monkeypatch):
    run_pipeline(**insumos)
    antes = {p: p.read_bytes() for p in _saidas(insumos)}

    def falha(*args, **kwargs):
        raise ValueError("falha após a Silver")

    monkeypatch.setattr(gold, "construir", falha)
    with pytest.raises(ValueError, match="após a Silver"):
        run_pipeline(**insumos)

    assert antes == {p: p.read_bytes() for p in _saidas(insumos)}
    assert not list(insumos["gold_dir"].glob(".agua-*"))
    assert not list(insumos["silver_path"].parent.glob(".agua-*"))


def test_destino_nao_sobrescreve_a_fonte(insumos):
    antes = insumos["raw_path"].read_bytes()
    with pytest.raises(ValueError, match="colide"):
        run_pipeline("silver", **{**insumos, "silver_path": insumos["raw_path"]})
    assert insumos["raw_path"].read_bytes() == antes


def test_etapa_invalida():
    with pytest.raises(ValueError, match="Etapa"):
        run_pipeline("bronze")


@pytest.mark.parametrize(("alteracao", "mensagem"), [
    (lambda df: df.drop(columns="y1999"), "Colunas ausentes"),
    (lambda df: df.assign(y2026=1.0), "fora do contrato"),
    (lambda df: df.assign(GEOCODE=101), "GEOCODE duplicado"),
    (lambda df: df.assign(GEOCODE=[101.5, 102.0]), "GEOCODE inválido"),
    (lambda df: df.assign(CLASS_ID=2), "Classe"),
    (lambda df: df.assign(y1999=[1.0, None]), "nulas"),
    (lambda df: df.assign(y1999=[1.0, -1.0]), "negativas"),
    (lambda df: df.iloc[0:0], "vazia"),
])
def test_validacao_raw_reprova(alteracao, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        silver.validar_raw(alteracao(_planilha({}, {})))


def _insumos_gold():
    agua = silver.transformar(_planilha({}, {}))
    hidrografia = pd.DataFrame({"codigo_ti": pd.array(["101", "102"], dtype="string")})
    return agua, hidrografia


@pytest.mark.parametrize(("alteracao", "mensagem"), [
    (lambda a, h: (pd.concat([a, a.head(1)]), h), "duplicada"),
    (lambda a, h: (a.drop(index=0), h), "incompleta"),
    (lambda a, h: (a.assign(area_agua_ha=float("inf")), h), "não finita"),
    (lambda a, h: (a, h.head(1)), "sem correspondência"),
    (lambda a, h: (a, pd.concat([h, h.head(1)])), "territorial nulo ou duplicado"),
])
def test_contrato_da_gold_reprova(alteracao, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        gold.validar(*alteracao(*_insumos_gold()))
