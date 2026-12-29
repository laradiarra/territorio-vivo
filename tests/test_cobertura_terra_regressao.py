"""Regressão da PoC 004 contra o notebook, somente com os dados locais.

As referências vivem em `tests/referencias/`; o pipeline não as conhece. A
tolerância de 1 ha (cerca de 11 pixels) absorve o arredondamento das referências
e diferenças de borda entre versões de PROJ/GEOS, mas não uma mudança de método:
incluir os pixels apenas tocados pelo polígono deslocaria centenas de hectares.
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from territorio_vivo.cobertura_terra.contrato import INDICADORES_FILE, TRANSICOES_FILE
from territorio_vivo.cobertura_terra.pipeline import nome_analise, run_pipeline
from territorio_vivo.config import (
    MAPBIOMAS_COBERTURA_DIR,
    MAPBIOMAS_COBERTURA_RASTER,
    MAPBIOMAS_LEGENDA_PATH,
    TI_SILVER_PATH,
)

REFERENCIA = json.loads(
    (Path(__file__).parent / "referencias" / "cobertura_ti1501_2000_2025.json")
    .read_text(encoding="utf-8")
)
RASTERS = {
    ano: MAPBIOMAS_COBERTURA_DIR / MAPBIOMAS_COBERTURA_RASTER.format(ano=ano)
    for ano in REFERENCIA["sha256_rasters"]
}


@pytest.mark.skipif(
    not all(p.is_file() for p in [*RASTERS.values(), MAPBIOMAS_LEGENDA_PATH, TI_SILVER_PATH]),
    reason="Dados locais da PoC 004 indisponíveis",
)
def test_resultados_do_notebook(tmp_path):
    for ano, path in RASTERS.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != REFERENCIA["sha256_rasters"][ano]:
            pytest.skip(f"Raster de {ano} difere do usado na referência")

    parametros = REFERENCIA["parametros"]
    run_pipeline(**parametros, silver_dir=tmp_path / "silver", gold_dir=tmp_path / "gold")
    gold = tmp_path / "gold" / nome_analise(**parametros)

    indicadores = pd.read_parquet(gold / INDICADORES_FILE).set_index("zona")
    for zona, esperados in REFERENCIA["indicadores"].items():
        for coluna, valor in esperados.items():
            tolerancia = REFERENCIA[
                "tolerancia_pct" if coluna.startswith("percentual") else "tolerancia_ha"
            ]
            assert indicadores.at[zona, coluna] == pytest.approx(valor, abs=tolerancia)

    matriz = pd.read_parquet(gold / TRANSICOES_FILE).set_index(
        ["zona", "classe_origem", "classe_destino"]
    )["area_ha"]
    for t in REFERENCIA["transicoes"]:
        assert matriz[(t["zona"], t["origem"], t["destino"])] == pytest.approx(
            t["area_ha"], abs=REFERENCIA["tolerancia_ha"]
        )
