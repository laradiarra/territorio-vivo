"""PoC 005 com alertas e território sintéticos, sem depender de `data/`."""

import hashlib
import json
from datetime import date

import geopandas as gpd
import pandas as pd
import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

from territorio_vivo.alertas_desmatamento.__main__ import main
from territorio_vivo.alertas_desmatamento.contrato import (
    CRS_AREA,
    GOLD_FILES,
    GOLD_REPORT,
    INDICADORES_FILE,
    INTERSECOES_FILE,
    SERIE_FILE,
    SILVER_FILE,
    SILVER_FILES,
    SILVER_REPORT,
    VETORES_FILE,
    ZONAS_FILE,
)
from territorio_vivo.alertas_desmatamento.pipeline import run_pipeline
from territorio_vivo.processing.zonas import nome_analise
from territorio_vivo.quality.errors import QualityError
from territorio_vivo.quality.gate import QualityGateError

# TI de 0,02° de lado; entorno de 1 km (cerca de 0,009°).
TI = box(-45.96, -3.06, -45.94, -3.04)
ANALISE = nome_analise("101", 2019, 2025, 1000)
DENTRO = box(-45.955, -3.050, -45.953, -3.048)
ATRAVESSA = box(-45.961, -3.046, -45.959, -3.044)  # metade em cada zona
SOBREPOSTO_A = box(-45.937, -3.052, -45.935, -3.050)
SOBREPOSTO_B = box(-45.936, -3.052, -45.934, -3.050)  # metade sobre o anterior
ENCOSTA = box(-45.950, -3.040, -45.948, -3.038)  # toca o limite, por fora
CANTO = box(-45.9325, -3.0325, -45.9320, -3.0320)  # na caixa, fora do buffer
FORA_DO_PERIODO = box(-45.950, -3.056, -45.948, -3.054)
LONGE = box(-45.0, -3.0, -44.999, -2.999)

ALERTAS = [
    # código, ano, vetor, área informada (ha), geometria
    (1, 2019, "agriculture", 4.9, DENTRO),
    (2, 2020, "agriculture", 4.9, ATRAVESSA),
    (3, 2021, "agriculture", 4.9, SOBREPOSTO_A),
    (4, 2021, "mining", 4.9, SOBREPOSTO_B),
    (5, 2022, "categoria_nova", 4.9, ENCOSTA),
    (6, 2023, "agriculture", 0.3, CANTO),
    (7, 2026, "agriculture", 4.9, FORA_DO_PERIODO),
    (8, 2020, "agriculture", 4.9, LONGE),
]


def gravar_fonte(pasta, linhas=ALERTAS, nome="alertas_publicados_BR_20261219-1207_teste"):
    codigos, anos, vetores, areas, geometrias = (list(c) for c in zip(*linhas))
    dados = gpd.GeoDataFrame(
        {
            "codealerta": pd.array(codigos, dtype="int32"),
            "fonte": ["{SAD}"] * len(linhas),
            "bioma": ["Amazônia"] * len(linhas),
            "estado": ["MARANHÃO"] * len(linhas),
            "municipio": ["Sintético"] * len(linhas),
            "areaha": areas,
            "anodetec": pd.array(anos, dtype="int32"),
            "datadetec": [date(a, 1, 1).isoformat() for a in anos],
            "dtimgant": [date(a - 1, 12, 1).isoformat() for a in anos],
            "dtimgdep": [date(a, 1, 1).isoformat() for a in anos],
            "dtpubli": [date(a, 4, 11).isoformat() for a in anos],
            "vpressao": vetores,
        },
        geometry=geometrias, crs="EPSG:4674",
    )
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / f"{nome}.shp"
    dados.to_file(caminho, engine="pyogrio", encoding="UTF-8")
    return caminho


@pytest.fixture
def insumos(tmp_path):
    raw = tmp_path / "raw"
    fonte = gravar_fonte(raw)
    gpd.GeoDataFrame(
        {"codigo_ti": pd.array(["101"], dtype="string"), "nome_ti": ["Sintética"]},
        geometry=[MultiPolygon([TI])], crs="EPSG:4674",
    ).to_parquet(raw / "ti.parquet", index=False)
    return {
        "codigo_ti": "101",
        "distancia_km": 1.0,
        "fonte_path": fonte,
        "ti_path": raw / "ti.parquet",
        "silver_dir": tmp_path / "silver",
        "gold_dir": tmp_path / "gold",
    }


def _ha(geometria):
    return gpd.GeoSeries([geometria], crs="EPSG:4674").to_crs(CRS_AREA).area.iloc[0] / 10_000


def _gold(insumos, nome, analise=ANALISE):
    caminho = insumos["gold_dir"] / analise / nome
    leitor = gpd.read_parquet if nome in (INTERSECOES_FILE, ZONAS_FILE) else pd.read_parquet
    return leitor(caminho)


def _relatorio(insumos, analise=ANALISE):
    return json.loads(
        (insumos["gold_dir"] / analise / GOLD_REPORT).read_text(encoding="utf-8")
    )


def _publicados(insumos):
    return [insumos["silver_dir"] / ANALISE / n for n in SILVER_FILES] + [
        insumos["gold_dir"] / ANALISE / n for n in (*GOLD_FILES, GOLD_REPORT)
    ]


def _hashes(caminhos):
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in caminhos}


def _sem_saidas(insumos):
    assert not any(p.exists() for p in _publicados(insumos))
    assert not [p for d in ("silver_dir", "gold_dir") for p in insumos[d].rglob(".*")]


def test_silver_guarda_somente_o_recorte_e_distingue_as_areas(insumos):
    run_pipeline(**insumos)
    silver = gpd.read_parquet(insumos["silver_dir"] / ANALISE / SILVER_FILE)
    # Todos os anos do recorte; o alerta distante não é carregado.
    assert silver["codigo_alerta"].tolist() == [1, 2, 3, 4, 5, 6, 7]
    assert silver.crs.to_epsg() == 4674
    assert set(silver.geom_type) == {"MultiPolygon"}
    assert silver["area_informada_ha"].iloc[0] == 4.9
    assert silver["area_calculada_ha"].iloc[0] == pytest.approx(_ha(DENTRO))
    assert silver["versao_fonte"].unique().tolist() == ["2026-12-19T12:07"]

    relatorio = json.loads(
        (insumos["silver_dir"] / ANALISE / SILVER_REPORT).read_text(encoding="utf-8")
    )
    assert relatorio["feicoes_nacionais"] == 8 and relatorio["candidatos"] == 7
    assert relatorio["escopo_espacial"]["codigo_ti"] == "101"
    assert {r["status"] for r in relatorio["qualidade"]} == {"PASS"}
    assert all("sha256" in f for f in relatorio["fontes"])


def test_alerta_que_atravessa_o_limite_conta_nas_duas_zonas(insumos):
    run_pipeline(**insumos)
    detalhe = _gold(insumos, INTERSECOES_FILE)
    partes = detalhe[detalhe["codigo_alerta"] == 2].set_index("zona")
    assert set(partes.index) == {"interior", "entorno"}
    assert partes["area_intersectada_ha"].sum() == pytest.approx(_ha(ATRAVESSA), rel=1e-4)
    assert partes.at["interior", "area_intersectada_ha"] == pytest.approx(_ha(ATRAVESSA) / 2, rel=1e-3)
    assert partes["area_alerta_ha"].tolist() == pytest.approx([_ha(ATRAVESSA)] * 2)
    assert detalhe.crs.to_epsg() == 4674

    relatorio = _relatorio(insumos)
    assert relatorio["alertas_distintos"] == 5
    assert relatorio["intersecoes"] == 6
    assert relatorio["alertas_nas_duas_zonas"] == 1
    assert relatorio["candidatos_espaciais"] == 7
    assert relatorio["candidatos_no_periodo"] == 6


def test_contato_de_borda_e_canto_da_caixa_nao_geram_area(insumos):
    run_pipeline(**insumos)
    detalhe = _gold(insumos, INTERSECOES_FILE)
    assert detalhe.loc[detalhe["codigo_alerta"] == 5, "zona"].tolist() == ["entorno"]
    assert not detalhe["codigo_alerta"].isin([6, 7, 8]).any()


def test_sobreposicao_nao_e_contada_duas_vezes(insumos):
    run_pipeline(**insumos)
    entorno = _gold(insumos, INDICADORES_FILE).set_index("zona").loc["entorno"]
    esperado = _ha(shapely.union_all([SOBREPOSTO_A, SOBREPOSTO_B]))
    repetida = _ha(SOBREPOSTO_A.intersection(SOBREPOSTO_B))
    assert entorno["diferenca_sobreposicao_ha"] == pytest.approx(repetida, rel=1e-4)
    assert entorno["area_somada_ha"] - entorno["area_sem_sobreposicao_ha"] == pytest.approx(
        entorno["diferenca_sobreposicao_ha"]
    )
    assert entorno["area_sem_sobreposicao_ha"] > esperado  # inclui os alertas 2 e 5


def test_indicadores_serie_e_vetores(insumos):
    run_pipeline(**insumos)
    indicadores = _gold(insumos, INDICADORES_FILE).set_index("zona")
    interior = indicadores.loc["interior"]
    areas = _gold(insumos, INTERSECOES_FILE).query("zona == 'interior'")["area_intersectada_ha"]
    assert interior["quantidade_alertas"] == 2
    assert interior["area_media_ha"] == pytest.approx(areas.mean())
    assert interior["area_mediana_ha"] == pytest.approx(areas.median())
    assert interior["maior_intersecao_ha"] == pytest.approx(areas.max())
    assert interior["percentual_area_com_alertas"] == pytest.approx(
        interior["area_sem_sobreposicao_ha"] / interior["area_zona_ha"] * 100
    )
    assert interior["alertas_por_100_km2"] == pytest.approx(2 / interior["area_zona_ha"] * 10_000)
    assert interior["area_zona_ha"] == pytest.approx(_ha(TI), rel=1e-6)
    assert interior["dias_publicacao_mediana"] == 100.5  # 100 e 101 dias (ano bissexto)

    serie = _gold(insumos, SERIE_FILE)
    assert len(serie) == 2 * 7
    assert serie.groupby("zona")["quantidade_alertas"].sum().to_dict() == {"interior": 2, "entorno": 4}

    vetores = _gold(insumos, VETORES_FILE).set_index(["zona", "vetor_pressao"])
    assert vetores.at[("entorno", "mining"), "quantidade_alertas"] == 1
    assert vetores.at[("entorno", "categoria_nova"), "quantidade_alertas"] == 1
    assert vetores.at[("interior", "mining"), "quantidade_alertas"] == 0

    zonas = _gold(insumos, ZONAS_FILE).to_crs(CRS_AREA).set_index("zona")
    assert zonas.geometry["interior"].intersection(zonas.geometry["entorno"]).area < 1


@pytest.mark.parametrize("linhas", [
    [ALERTAS[-1]],  # nenhum candidato espacial
    [ALERTAS[-2]],  # candidato, mas fora do período
])
def test_ausencia_de_registros_gera_zeros_e_medidas_indefinidas(insumos, tmp_path, linhas):
    insumos["fonte_path"] = gravar_fonte(tmp_path / "vazio", linhas)
    run_pipeline(**insumos)
    indicadores = _gold(insumos, INDICADORES_FILE)
    assert indicadores["quantidade_alertas"].tolist() == [0, 0]
    assert indicadores["area_sem_sobreposicao_ha"].tolist() == [0, 0]
    assert indicadores["area_media_ha"].isna().all()
    assert indicadores["dias_publicacao_mediana"].isna().all()
    assert len(_gold(insumos, SERIE_FILE)) == 14
    assert _gold(insumos, VETORES_FILE).empty
    assert _gold(insumos, INTERSECOES_FILE).empty
    assert _relatorio(insumos)["indicadores"]["interior"]["area_media_ha"] is None


@pytest.mark.parametrize("alteracao", [
    {"geometria": Polygon([(-45.955, -3.05), (-45.953, -3.048), (-45.953, -3.05), (-45.955, -3.048)])},
    {"codigo": 2},  # identificador duplicado
])
def test_dados_criticos_invalidos_interrompem_sem_publicar(insumos, tmp_path, alteracao):
    codigo, ano, vetor, area, geometria = ALERTAS[0]
    linha = (alteracao.get("codigo", codigo), ano, vetor, area, alteracao.get("geometria", geometria))
    insumos["fonte_path"] = gravar_fonte(tmp_path / "ruim", [linha, *ALERTAS[1:]])
    with pytest.raises(QualityGateError):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_parametros_diferentes_nao_se_sobrescrevem(insumos):
    run_pipeline(**insumos)
    antes = _hashes(_publicados(insumos))
    run_pipeline(**insumos, ano_inicial=2021, ano_final=2021)
    run_pipeline(**{**insumos, "distancia_km": 2.0})
    assert _hashes(_publicados(insumos)) == antes
    um_ano = _gold(insumos, SERIE_FILE, nome_analise("101", 2021, 2021, 1000))
    assert um_ano["ano"].unique().tolist() == [2021]


def test_reexecucao_e_etapas_isoladas_reproduzem_as_tabelas(insumos):
    run_pipeline("silver", **insumos)
    run_pipeline("gold", **insumos)
    primeira = _gold(insumos, INDICADORES_FILE)
    run_pipeline(**insumos)
    pd.testing.assert_frame_equal(primeira, _gold(insumos, INDICADORES_FILE))


def test_gold_recusa_silver_de_outro_territorio_ou_alterada(insumos):
    run_pipeline("silver", **insumos)
    silver = insumos["silver_dir"] / ANALISE / SILVER_FILE
    gpd.read_parquet(silver).iloc[:2].to_parquet(silver, index=False)
    with pytest.raises(QualityError, match="divergem"):
        run_pipeline("gold", **insumos)

    run_pipeline("silver", **insumos)
    ti = gpd.read_parquet(insumos["ti_path"])
    ti.assign(nome_ti="Outra").to_parquet(insumos["ti_path"], index=False)
    with pytest.raises(QualityError, match="territorial mudou"):
        run_pipeline("gold", **insumos)


@pytest.mark.parametrize("parametros", [
    {"ano_inicial": 2018}, {"ano_inicial": 2024, "ano_final": 2023}, {"ano_final": 2027},
    {"distancia_km": 0}, {"distancia_km": float("nan")}, {"codigo_ti": "../1"},
    {"etapa": "outra"},
])
def test_parametros_invalidos(insumos, parametros):
    with pytest.raises(ValueError):
        run_pipeline(**{**insumos, **parametros})
    _sem_saidas(insumos)


def test_fontes_nao_sao_modificadas(insumos):
    fontes = [*insumos["fonte_path"].parent.iterdir()]
    antes = _hashes(fontes)
    run_pipeline(**insumos)
    assert _hashes(fontes) == antes


def test_recusa_formato_disfarcado_de_shapefile(insumos):
    insumos["fonte_path"].write_text("<OGRVRTDataSource/>", encoding="utf-8")
    with pytest.raises((ValueError, RuntimeError)):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_cli(insumos, capsys):
    argumentos = [
        "--codigo-ti", "101", "--distancia-km", "1", "--fonte", str(insumos["fonte_path"]),
        "--ti", str(insumos["ti_path"]), "--silver-dir", str(insumos["silver_dir"]),
        "--gold-dir", str(insumos["gold_dir"]),
    ]
    assert main(argumentos) == 0
    assert '"status": "CONCLUIDO"' in capsys.readouterr().out
    assert main([*argumentos, "--codigo-ti", "999"]) == 1
