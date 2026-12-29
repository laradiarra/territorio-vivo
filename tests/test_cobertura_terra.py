"""PoC 004 com rasters e polígonos sintéticos, sem depender de `data/`."""

import hashlib
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from pyproj import Geod
from rasterio.transform import from_origin
from shapely.geometry import MultiPolygon, box

from territorio_vivo.cobertura_terra import raster
from territorio_vivo.cobertura_terra.__main__ import main
from territorio_vivo.cobertura_terra.contrato import (
    AUSENTE,
    COBERTURA_FILE,
    DIM_CLASSES_FILE,
    GOLD_FILES,
    GOLD_REPORT,
    INDICADORES_FILE,
    MANIFESTO_FILE,
    MAPA_FILE,
    OBSERVADA,
    SEM_DADOS,
    SILVER_FILES,
    TRANSICOES_FILE,
    VARIACAO_FILE,
)
from territorio_vivo.cobertura_terra.pipeline import nome_analise, run_pipeline
from territorio_vivo.quality.errors import QualityError

# Grade de 100 x 100 pixels de 0,001°. A TI ocupa as linhas e colunas 40 a 59.
TRANSFORM = from_origin(-46.0, -3.0, 0.001, 0.001)
TI = box(-45.96, -3.06, -45.94, -3.04)
INTERIOR_PX = 400
ANALISE = nome_analise("101", 2000, 2025, 1000)


def _gravar(path, dados, transform=TRANSFORM, crs="EPSG:4326", nodata=-9999):
    with rasterio.open(
        path, "w", driver="GTiff", width=dados.shape[1], height=dados.shape[0],
        count=1, dtype="int16", crs=crs, transform=transform, nodata=nodata,
    ) as dst:
        dst.write(dados.astype("int16"), 1)


def _classes():
    """2000: só floresta. 2025: mudanças conhecidas no interior e no entorno."""
    inicial = np.full((100, 100), 3)
    final = inicial.copy()
    final[40:50, 40:60] = 15  # 200 pixels do interior
    final[50, 40:60] = 21  # 20 pixels do interior
    final[35, 45:55] = 30  # 10 pixels do entorno
    return inicial, final


@pytest.fixture
def insumos(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    inicial, final = _classes()
    _gravar(raw / "a.tif", inicial)
    _gravar(raw / "b.tif", final)
    (raw / "legenda.csv").write_text(
        "class_id,class_name_pt_br,class_name_en,hex_code\n"
        "3,Formação Florestal,Forest,#1f8d49\n15,Pastagem,Pasture,#edde8e\n"
        "21,Mosaico de usos,Mosaic,#ffefc3\n30,Mineração,Mining,#9c0027\n",
        encoding="utf-8",
    )
    gpd.GeoDataFrame(
        {"codigo_ti": pd.array(["101"], dtype="string"), "nome_ti": ["Sintética"]},
        geometry=[MultiPolygon([TI])], crs="EPSG:4674",
    ).to_parquet(raw / "ti.parquet", index=False)
    return {
        "codigo_ti": "101",
        "buffer_m": 1000,
        "raster_inicial": raw / "a.tif",
        "raster_final": raw / "b.tif",
        "legenda_path": raw / "legenda.csv",
        "ti_path": raw / "ti.parquet",
        "silver_dir": tmp_path / "silver",
        "gold_dir": tmp_path / "gold",
    }


def _gold(insumos, nome):
    return pd.read_parquet(insumos["gold_dir"] / ANALISE / nome)


def _publicados(insumos):
    silver = insumos["silver_dir"] / ANALISE
    gold = insumos["gold_dir"] / ANALISE
    return [silver / n for n in SILVER_FILES] + [gold / n for n in (*GOLD_FILES, GOLD_REPORT)]


def _hashes(caminhos):
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in caminhos}


def _fontes(insumos):
    chaves = ("raster_inicial", "raster_final", "legenda_path", "ti_path")
    return [insumos[c] for c in chaves]


def _temporarios(insumos):
    return [p for d in ("silver_dir", "gold_dir") for p in insumos[d].rglob(".*")]


def _sem_saidas(insumos):
    assert not any(p.exists() for p in _publicados(insumos))
    assert not _temporarios(insumos)


# --- Resultados analíticos ---------------------------------------------------


def test_transicoes_e_indicadores_conhecidos(insumos):
    run_pipeline(**insumos)
    matriz = _gold(insumos, TRANSICOES_FILE)
    pixels = matriz.set_index(["zona", "classe_origem", "classe_destino"])["quantidade_pixels"]
    assert pixels[("interior", 3, 15)] == 200
    assert pixels[("interior", 3, 21)] == 20
    assert pixels[("interior", 3, 3)] == INTERIOR_PX - 220
    assert pixels[("entorno", 3, 30)] == 10
    assert set(pixels["entorno"].index) == {(3, 3), (3, 30)}

    indicadores = _gold(insumos, INDICADORES_FILE).set_index("zona")
    assert indicadores.at["interior", "percentual_area_alterada"] == pytest.approx(55, abs=0.01)
    assert indicadores.at["interior", "quantidade_pixels_analisados"] == INTERIOR_PX


def test_areas_se_conservam_nas_agregacoes(insumos):
    run_pipeline(**insumos)
    indicadores = _gold(insumos, INDICADORES_FILE).set_index("zona")
    cobertura = _gold(insumos, COBERTURA_FILE)
    variacao = _gold(insumos, VARIACAO_FILE)
    matriz = _gold(insumos, TRANSICOES_FILE)

    for zona, linha in indicadores.iterrows():
        analisada = linha["area_analisada_ha"]
        por_ano = cobertura[cobertura["zona"] == zona].groupby("ano")["area_ha"].sum()
        assert por_ano.to_numpy() == pytest.approx([analisada, analisada])
        assert matriz.loc[matriz["zona"] == zona, "area_ha"].sum() == pytest.approx(analisada)
        assert linha["area_alterada_ha"] + linha["area_classe_mantida_ha"] == pytest.approx(analisada)
        da_zona = variacao[variacao["zona"] == zona]
        assert da_zona["variacao_ha"].sum() == pytest.approx(0, abs=1e-6)

    # A soma dos pixels aproxima a área geodésica do polígono.
    geodesica = abs(Geod(ellps="WGS84").geometry_area_perimeter(TI)[0]) / 10_000
    assert indicadores.at["interior", "area_analisada_ha"] == pytest.approx(geodesica, rel=1e-4)


def test_area_do_pixel_varia_com_a_latitude(tmp_path):
    path = tmp_path / "g.tif"
    _gravar(path, np.full((3, 2), 3), transform=from_origin(-46, 0, 1, 10))
    areas = raster.area_por_linha_m2(raster.ler_grade(path))
    assert areas[0] > areas[1] > areas[2]
    esperada = abs(Geod(ellps="WGS84").polygon_area_perimeter(
        [-46, -45, -45, -46], [0, 0, -10, -10])[0])
    assert areas[0] == pytest.approx(esperada)


def test_classe_ausente_tem_area_zero_e_variacao_percentual_nula(insumos):
    run_pipeline(**insumos)
    cobertura = _gold(insumos, COBERTURA_FILE).set_index(["zona", "ano", "classe_id"])
    ausente = cobertura.loc[("interior", 2000, 15)]
    assert (ausente["status_observacao"], ausente["area_ha"]) == (AUSENTE, 0)
    assert cobertura.loc[("interior", 2025, 15), "status_observacao"] == OBSERVADA

    variacao = _gold(insumos, VARIACAO_FILE).set_index(["zona", "classe_id"])
    assert pd.isna(variacao.loc[("interior", 15), "variacao_pct"])
    assert variacao.loc[("interior", 15), "variacao_ha"] > 0
    assert variacao.loc[("interior", 30), "status_observacao"] == AUSENTE


def test_mascaras_sao_exclusivas(insumos):
    grade = raster.ler_grade(insumos["raster_inicial"])
    ti = gpd.GeoSeries([TI], crs="EPSG:4674")
    mascaras = raster.mascaras_zonais(raster.construir_area_estudo(ti, 1000, grade.crs), grade)
    assert mascaras["interior"].sum() == INTERIOR_PX
    assert mascaras["entorno"].sum() > 0
    assert not (mascaras["interior"] & mascaras["entorno"]).any()


def test_mapa_de_mudancas_na_grade_original(insumos):
    run_pipeline(**insumos)
    with rasterio.open(insumos["gold_dir"] / ANALISE / MAPA_FILE) as src:
        mapa = src.read(1)
        assert (src.shape, src.transform, src.nodata) == ((100, 100), TRANSFORM, 255)
        assert src.tags()["categoria_1"] == "Formação Florestal para Pastagem"
    assert (mapa == 1).sum() == 200
    assert (mapa == 2).sum() == 20
    assert (mapa == 4).sum() == 10
    assert mapa[0, 0] == 255


# --- Ausência de dados -------------------------------------------------------


def _apagar_final(insumos, linhas, colunas):
    _, final = _classes()
    final[linhas, colunas] = -9999
    _gravar(insumos["raster_final"], final)


def test_nodata_na_area_de_estudo_interrompe_por_padrao(insumos):
    _apagar_final(insumos, 45, slice(40, 60))
    with pytest.raises(QualityError, match="sem dados"):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_nodata_tolerado_e_excluido_das_transicoes(insumos):
    _apagar_final(insumos, 45, slice(40, 60))
    run_pipeline(**insumos, tolerancia_sem_dados_pct=10)

    linha = _gold(insumos, INDICADORES_FILE).set_index("zona").loc["interior"]
    assert linha["quantidade_pixels_analisados"] == INTERIOR_PX - 20
    assert linha["area_sem_dados_ha"] > 0
    assert linha["area_analisada_ha"] + linha["area_sem_dados_ha"] == pytest.approx(
        linha["area_rasterizada_ha"]
    )
    cobertura = _gold(insumos, COBERTURA_FILE)
    por_ano = cobertura[cobertura["zona"] == "interior"].groupby("ano")["quantidade_pixels"].sum()
    assert por_ano.to_dict() == {2000: INTERIOR_PX, 2025: INTERIOR_PX - 20}
    with rasterio.open(insumos["gold_dir"] / ANALISE / MAPA_FILE) as src:
        assert (src.read(1)[45, 40:60] == 255).all()


def test_zona_sem_nenhum_dado_fica_nula_e_nao_zero(insumos):
    _apagar_final(insumos, slice(40, 60), slice(40, 60))
    resumo = run_pipeline(**insumos, tolerancia_sem_dados_pct=100)

    cobertura = _gold(insumos, COBERTURA_FILE)
    vazia = cobertura[(cobertura["zona"] == "interior") & (cobertura["ano"] == 2025)]
    assert vazia["status_observacao"].eq(SEM_DADOS).all()
    assert vazia["area_ha"].isna().all()
    variacao = _gold(insumos, VARIACAO_FILE)
    da_zona = variacao[variacao["zona"] == "interior"]
    assert da_zona["status_observacao"].eq(SEM_DADOS).all()
    assert da_zona["variacao_ha"].isna().all()
    assert resumo["gold"]["indicadores"]["interior"]["area_alterada_ha"] is None


# --- Contrato das entradas ---------------------------------------------------


@pytest.mark.parametrize("alteracao", [
    {"transform": from_origin(-46.0005, -3.0, 0.001, 0.001)},
    {"crs": "EPSG:4674"},
])
def test_grades_incompativeis(insumos, alteracao):
    _gravar(insumos["raster_final"], _classes()[1], **alteracao)
    with pytest.raises(QualityError, match="incompatíveis"):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_dimensoes_diferentes(insumos):
    _gravar(insumos["raster_final"], _classes()[1][:-1])
    with pytest.raises(QualityError, match="mesmas_dimensoes"):
        run_pipeline(**insumos)


@pytest.mark.parametrize("alteracao, mensagem", [
    ({"nodata": None}, "NoData não declarado"),
    ({"crs": "EPSG:32723"}, "geográfico"),
])
def test_raster_fora_do_contrato(insumos, alteracao, mensagem):
    _gravar(insumos["raster_inicial"], _classes()[0], **alteracao)
    with pytest.raises(QualityError, match=mensagem):
        run_pipeline(**insumos)


def test_classe_desconhecida(insumos):
    _, final = _classes()
    final[0, 0] = 99
    _gravar(insumos["raster_final"], final)
    with pytest.raises(QualityError, match="99"):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


@pytest.mark.parametrize("origem_x, mensagem", [
    (-45.95, "cobre parcialmente"),
    (-40.0, "não cobre"),
])
def test_recorte_insuficiente(insumos, origem_x, mensagem):
    transform = from_origin(origem_x, -3.0, 0.001, 0.001)
    for chave, dados in zip(("raster_inicial", "raster_final"), _classes()):
        _gravar(insumos[chave], dados, transform=transform)
    with pytest.raises(QualityError, match=mensagem):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_buffer_maior_que_o_recorte(insumos):
    with pytest.raises(QualityError, match="falta em"):
        run_pipeline(**{**insumos, "buffer_m": 20_000})


def test_outro_formato_disfarcado_de_geotiff(insumos):
    insumos["raster_final"].write_text("<VRTDataset/>", encoding="utf-8")
    with pytest.raises(QualityError, match="não é um GeoTIFF"):
        run_pipeline(**insumos)


def test_territorio_inexistente(insumos):
    with pytest.raises(QualityError, match="encontrados 0"):
        run_pipeline(**{**insumos, "codigo_ti": "999"})


@pytest.mark.parametrize("parametros", [
    {"etapa": "outra"},
    {"codigo_ti": "../1"},
    {"ano_inicial": 2025, "ano_final": 2000},
    {"buffer_m": 0},
    {"buffer_m": float("nan")},
    {"tolerancia_sem_dados_pct": 101},
])
def test_parametros_invalidos(insumos, parametros):
    with pytest.raises(ValueError):
        run_pipeline(**{**insumos, **parametros})
    _sem_saidas(insumos)


# --- Proteção, publicação e rastreabilidade ----------------------------------


def test_entradas_nao_sao_alteradas(insumos):
    antes = _hashes(_fontes(insumos))
    run_pipeline(**insumos)
    assert _hashes(_fontes(insumos)) == antes
    assert not _temporarios(insumos)


def test_destino_nao_pode_ser_uma_entrada(insumos):
    destino = insumos["gold_dir"] / ANALISE / MAPA_FILE
    destino.parent.mkdir(parents=True)
    insumos["raster_final"].replace(destino)
    antes = destino.read_bytes()
    with pytest.raises(ValueError, match="colide"):
        run_pipeline(**{**insumos, "raster_final": destino})
    assert destino.read_bytes() == antes


def test_falha_preserva_a_publicacao_anterior(insumos, monkeypatch):
    run_pipeline(**insumos)
    antes = _hashes(_publicados(insumos))

    def falhar(*args, **kwargs):
        raise OSError("disco cheio")

    monkeypatch.setattr(raster, "gravar_mapa", falhar)
    with pytest.raises(OSError):
        run_pipeline(**insumos)
    assert _hashes(_publicados(insumos)) == antes
    assert not _temporarios(insumos)


def test_fonte_alterada_durante_a_execucao_impede_publicar(insumos, monkeypatch):
    original = raster.gravar_mapa

    def alterar_fonte(*args, **kwargs):
        original(*args, **kwargs)
        with insumos["legenda_path"].open("a", encoding="utf-8") as stream:
            stream.write("39,Soja,Soybean,#f5b3c8\n")

    monkeypatch.setattr(raster, "gravar_mapa", alterar_fonte)
    with pytest.raises(ValueError, match="alterada"):
        run_pipeline(**insumos)
    _sem_saidas(insumos)


def test_etapas_isoladas_e_manifesto(insumos):
    run_pipeline("silver", **insumos)
    silver = insumos["silver_dir"] / ANALISE
    assert not (insumos["gold_dir"] / ANALISE).exists()
    assert not list(silver.rglob("*.tif"))  # os GeoTIFFs não são duplicados
    assert len(pd.read_parquet(silver / DIM_CLASSES_FILE)) == 4

    manifesto = json.loads((silver / MANIFESTO_FILE).read_text(encoding="utf-8"))
    esperados = _hashes([insumos["raster_inicial"], insumos["raster_final"]])
    assert [r["sha256"] for r in manifesto["rasters"]] == list(esperados.values())

    relatorio = run_pipeline("gold", **insumos)
    publicado = json.loads(
        (insumos["gold_dir"] / ANALISE / GOLD_REPORT).read_text(encoding="utf-8")
    )
    assert publicado["run_id"] == relatorio["run_id"]
    assert len(publicado["fontes"]) == 5


def test_gold_recusa_raster_diferente_do_manifesto(insumos):
    run_pipeline("silver", **insumos)
    _gravar(insumos["raster_final"], _classes()[0])
    with pytest.raises(QualityError, match="manifesto"):
        run_pipeline("gold", **insumos)


def test_reexecucao_produz_os_mesmos_produtos(insumos):
    run_pipeline(**insumos)
    gold = insumos["gold_dir"] / ANALISE
    antes = {n: pd.read_parquet(gold / n) for n in GOLD_FILES if n.endswith(".parquet")}
    mapa = (gold / MAPA_FILE).read_bytes()
    run_pipeline(**insumos)
    for nome, tabela in antes.items():
        pd.testing.assert_frame_equal(tabela, pd.read_parquet(gold / nome))
    assert (gold / MAPA_FILE).read_bytes() == mapa


def test_cli(insumos, capsys):
    argumentos = [
        "--codigo-ti", "101", "--buffer-m", "1000",
        "--raster-inicial", str(insumos["raster_inicial"]),
        "--raster-final", str(insumos["raster_final"]),
        "--legenda", str(insumos["legenda_path"]), "--ti", str(insumos["ti_path"]),
        "--silver-dir", str(insumos["silver_dir"]), "--gold-dir", str(insumos["gold_dir"]),
    ]
    assert main(argumentos) == 0
    assert "CONCLUIDO" in capsys.readouterr().out
    assert main([*argumentos, "--codigo-ti", "999"]) == 1
