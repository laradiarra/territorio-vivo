"""Gold da PoC 003: série anual e indicadores de água para todas as TIs.

O universo territorial é o dos indicadores hidrográficos (PoC 002). TIs sem
linha no MapBiomas permanecem com valores nulos, distintos de zero.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from .contrato import (
    ANO_FINAL, ANOS, COM_REGISTRO, HA_POR_KM2, INDICADORES_FILE,
    PERIODO_INICIAL, PERIODO_RECENTE, SEM_REGISTRO, SERIE_FILE,
)

logger = logging.getLogger(__name__)

_TERRITORIO = ["codigo_ti", "nome_ti", "ufs", "area_calculada_ha"]


def extrair(silver_path: Path, hidrografia_path: Path):
    agua = pd.read_parquet(silver_path)
    hidrografia = pd.read_parquet(hidrografia_path)
    agua["codigo_ti"] = agua["codigo_ti"].astype("string")
    hidrografia["codigo_ti"] = hidrografia["codigo_ti"].astype("string")
    return agua, hidrografia


def validar(agua: pd.DataFrame, hidrografia: pd.DataFrame) -> None:
    if agua.duplicated(["codigo_ti", "ano"]).any():
        raise ValueError("Chave TI-ano duplicada")

    if hidrografia["codigo_ti"].isna().any() or hidrografia["codigo_ti"].duplicated().any():
        raise ValueError("Código territorial nulo ou duplicado")

    if agua[["codigo_ti", "ano", "area_agua_ha"]].isna().any().any():
        raise ValueError("Valores obrigatórios nulos")

    if not np.isfinite(agua["area_agua_ha"]).all():
        raise ValueError("Área de água não finita")

    if agua["area_agua_ha"].lt(0).any():
        raise ValueError("Área de água negativa")

    # Médias de período sobre séries parciais não seriam comparáveis.
    anos_por_ti = agua.groupby("codigo_ti")["ano"].agg(set)
    if not anos_por_ti.map(lambda anos: anos == set(ANOS)).all():
        raise ValueError("Série temporal incompleta ou fora do contrato")

    if not set(agua["codigo_ti"]).issubset(hidrografia["codigo_ti"]):
        raise ValueError("Há códigos MapBiomas sem correspondência territorial")

    logger.info("Insumos validados")


def _status(merge: pd.Series) -> np.ndarray:
    return np.where(merge.eq("both"), COM_REGISTRO, SEM_REGISTRO)


def construir_serie_anual(agua: pd.DataFrame, hidrografia: pd.DataFrame) -> pd.DataFrame:
    anos = pd.DataFrame({"ano": sorted(agua["ano"].unique())})
    universo = hidrografia[_TERRITORIO].merge(anos, how="cross")

    gold = universo.merge(
        agua,
        on=["codigo_ti", "ano"],
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    gold["status_mapbiomas"] = _status(gold["_merge"])
    # O left join converteria o identificador da classe em float.
    if "classe_id" in gold:
        gold["classe_id"] = gold["classe_id"].astype("Int16")
    gold["area_agua_km2"] = gold["area_agua_ha"] / HA_POR_KM2
    denominador = gold["area_calculada_ha"].where(gold["area_calculada_ha"] > 0)
    gold["percentual_area_com_agua"] = gold["area_agua_ha"] / denominador * 100

    return (
        gold.drop(columns="_merge")
        .sort_values(["codigo_ti", "ano"])
        .reset_index(drop=True)
    )


def _media(agua: pd.DataFrame, periodo: tuple[int, int]) -> pd.Series:
    nome = f"media_{periodo[0]}_{periodo[1]}_ha"
    recorte = agua[agua["ano"].between(*periodo)]
    return recorte.groupby("codigo_ti")["area_agua_ha"].mean().rename(nome)


def construir_indicadores(agua: pd.DataFrame, hidrografia: pd.DataFrame) -> pd.DataFrame:
    resumo = agua.groupby("codigo_ti", as_index=False).agg(
        area_media_historica_ha=("area_agua_ha", "mean"),
        area_minima_historica_ha=("area_agua_ha", "min"),
        area_maxima_historica_ha=("area_agua_ha", "max"),
        anos_observados=("ano", "nunique"),
    )

    atual = (
        agua[agua["ano"].eq(ANO_FINAL)]
        .set_index("codigo_ti")["area_agua_ha"]
        .rename(f"area_agua_{ANO_FINAL}_ha")
    )
    inicial = _media(agua, PERIODO_INICIAL)
    recente = _media(agua, PERIODO_RECENTE)
    resumo = (
        resumo.join(inicial, on="codigo_ti")
        .join(recente, on="codigo_ti")
        .join(atual, on="codigo_ti")
    )

    resumo["variacao_ha"] = resumo[recente.name] - resumo[inicial.name]
    # Base zero: a variação percentual é indefinida, não zero nem infinita.
    base = resumo[inicial.name].where(resumo[inicial.name] > 0)
    resumo["variacao_pct"] = resumo["variacao_ha"] / base * 100

    gold = hidrografia.merge(
        resumo,
        on="codigo_ti",
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    gold["status_mapbiomas"] = _status(gold["_merge"])
    gold["anos_observados"] = gold["anos_observados"].astype("Int64")
    gold[f"area_agua_{ANO_FINAL}_km2"] = gold[atual.name] / HA_POR_KM2
    denominador = gold["area_calculada_ha"].where(gold["area_calculada_ha"] > 0)
    gold[f"pct_area_com_agua_{ANO_FINAL}"] = gold[atual.name] / denominador * 100

    return gold.drop(columns="_merge")


def construir(silver_path: Path, hidrografia_path: Path, destino: Path) -> dict:
    """Grava as duas tabelas Gold no diretório `destino` e retorna as contagens.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    agua, hidrografia = extrair(silver_path, hidrografia_path)
    validar(agua, hidrografia)

    serie = construir_serie_anual(agua, hidrografia)
    indicadores = construir_indicadores(agua, hidrografia)

    if len(serie) != len(hidrografia) * agua["ano"].nunique():
        raise ValueError("Contagem anual divergente")
    if serie.duplicated(["codigo_ti", "ano"]).any():
        raise ValueError("Chave anual duplicada")
    if len(indicadores) != len(hidrografia):
        raise ValueError("Contagem territorial divergente")

    for nome, tabela in ((SERIE_FILE, serie), (INDICADORES_FILE, indicadores)):
        tabela.to_parquet(destino / nome, compression="zstd", index=False)
        pd.testing.assert_frame_equal(
            tabela.reset_index(drop=True), pd.read_parquet(destino / nome)
        )

    com_registro = indicadores["status_mapbiomas"].eq(COM_REGISTRO)
    return {
        "territorios": len(indicadores),
        "registros_anuais": len(serie),
        "tis_com_registro": int(com_registro.sum()),
        "tis_sem_registro": int((~com_registro).sum()),
        "status": "CONCLUIDO",
    }
