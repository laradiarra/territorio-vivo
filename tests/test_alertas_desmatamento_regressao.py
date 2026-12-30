"""Regressão da PoC 005 contra o notebook, somente com os dados locais.

As referências vivem em `tests/referencias/`; o pipeline não as conhece. As
contagens são exatas; as áreas toleram 0,05 ha (arredondamento das referências e
diferenças de borda entre versões de PROJ/GEOS). Calcular em UTM, e não em
EPSG:6933, deslocaria o entorno em cerca de 0,17 ha.
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from territorio_vivo.alertas_desmatamento.contrato import INDICADORES_FILE, SERIE_FILE
from territorio_vivo.alertas_desmatamento.pipeline import run_pipeline
from territorio_vivo.config import ALERTAS_RAW_PATH, TI_SILVER_PATH
from territorio_vivo.processing.zonas import nome_analise

REFERENCIA = json.loads(
    (Path(__file__).parent / "referencias" / "alertas_ti1501_2019_2025.json")
    .read_text(encoding="utf-8")
)


@pytest.mark.skipif(
    not (ALERTAS_RAW_PATH.is_file() and TI_SILVER_PATH.is_file()),
    reason="Dados locais da PoC 005 indisponíveis",
)
def test_resultados_do_notebook(tmp_path):
    with ALERTAS_RAW_PATH.open("rb") as arquivo:
        if hashlib.file_digest(arquivo, "sha256").hexdigest() != REFERENCIA["sha256_shp"]:
            pytest.skip("Fonte de alertas difere da usada na referência")

    parametros = REFERENCIA["parametros"]
    resultado = run_pipeline(
        **parametros, silver_dir=tmp_path / "silver", gold_dir=tmp_path / "gold"
    )["gold"]
    for chave, valor in REFERENCIA["contagens"].items():
        assert resultado[chave] == valor, chave

    pasta = tmp_path / "gold" / nome_analise(
        parametros["codigo_ti"], parametros["ano_inicial"], parametros["ano_final"],
        parametros["distancia_km"] * 1000,
    )
    indicadores = pd.read_parquet(pasta / INDICADORES_FILE).set_index("zona")
    serie = pd.read_parquet(pasta / SERIE_FILE).set_index(["zona", "ano"])
    for zona, esperados in REFERENCIA["indicadores"].items():
        for coluna, valor in esperados.items():
            assert indicadores.at[zona, coluna] == pytest.approx(
                valor, abs=REFERENCIA["tolerancia_ha"]
            ), (zona, coluna)
        anos = serie.loc[zona]
        assert anos["quantidade_alertas"].tolist() == REFERENCIA["serie"][zona]["quantidade_alertas"]
        assert anos["area_somada_ha"].tolist() == pytest.approx(
            REFERENCIA["serie"][zona]["area_somada_ha"], abs=REFERENCIA["tolerancia_ha"]
        )
