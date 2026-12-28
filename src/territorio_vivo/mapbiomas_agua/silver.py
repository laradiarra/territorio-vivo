"""Silver da PoC 003: planilha larga do MapBiomas convertida em série TI × ano."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .contrato import ABA, ANO_FINAL, ANO_INICIAL, ANOS, CLASSE_AGUA, COLECAO

logger = logging.getLogger(__name__)

COLUNAS_ID = [
    "CATEGORY_NAME",
    "TERRITORY_NAME",
    "GEOCODE",
    "CLASS_ID",
    "CLASS_NAME",
]

COLUNAS_ANO = [f"y{ano}" for ano in ANOS]


def extrair(raw_path: Path) -> pd.DataFrame:
    logger.info("Lendo planilha MapBiomas: %s", raw_path)
    # openpyxl lê apenas os dados; as macros do .xlsm não são executadas.
    return pd.read_excel(raw_path, sheet_name=ABA, engine="openpyxl")


def validar_raw(df: pd.DataFrame) -> None:
    faltantes = set(COLUNAS_ID + COLUNAS_ANO) - set(df.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes: {sorted(faltantes)}")

    # Um ano fora do contrato (nova coleção) seria descartado em silêncio.
    extras = sorted(
        str(c) for c in df.columns
        if re.fullmatch(r"y\d{4}", str(c)) and c not in COLUNAS_ANO
    )
    if extras:
        raise ValueError(f"Anos fora do contrato {ANO_INICIAL}-{ANO_FINAL}: {extras}")

    if df.empty:
        raise ValueError("Planilha vazia")

    if df[COLUNAS_ID].isna().any().any():
        raise ValueError("Atributos de identificação nulos")

    codigos = pd.to_numeric(df["GEOCODE"], errors="raise")
    if (
        not np.isfinite(codigos).all()
        or (codigos <= 0).any()
        or (codigos % 1 != 0).any()
    ):
        raise ValueError("GEOCODE inválido")

    if codigos.duplicated().any():
        raise ValueError("GEOCODE duplicado")

    if not df["CLASS_ID"].eq(CLASSE_AGUA).all():
        raise ValueError("Classe de água inesperada")

    valores = df[COLUNAS_ANO].to_numpy(dtype="float64")
    # Célula vazia não é zero: a ausência de valor reprova a fonte.
    if not np.isfinite(valores).all():
        raise ValueError("Áreas nulas ou não finitas")

    if (valores < 0).any():
        raise ValueError("Áreas negativas")

    logger.info("Validação Raw aprovada")


def transformar(df: pd.DataFrame) -> pd.DataFrame:
    silver = df.melt(
        id_vars=COLUNAS_ID,
        value_vars=COLUNAS_ANO,
        var_name="ano",
        value_name="area_agua_ha",
    ).rename(columns={
        "CATEGORY_NAME": "categoria_fonte",
        "TERRITORY_NAME": "nome_ti_mapbiomas",
        "GEOCODE": "codigo_ti",
        "CLASS_ID": "classe_id",
        "CLASS_NAME": "classe_nome",
    })

    silver["codigo_ti"] = silver["codigo_ti"].astype("int64").astype("string")
    silver["ano"] = silver["ano"].str.removeprefix("y").astype("int16")
    silver["classe_id"] = silver["classe_id"].astype("int16")
    silver["area_agua_ha"] = silver["area_agua_ha"].astype("float64")

    return silver.sort_values(["codigo_ti", "ano"]).reset_index(drop=True)


def validar_silver(raw: pd.DataFrame, silver: pd.DataFrame) -> None:
    if len(silver) != len(raw) * len(ANOS):
        raise ValueError("Quantidade de registros divergente")

    if silver.duplicated(["codigo_ti", "ano"]).any():
        raise ValueError("Chave TI-ano duplicada")

    if silver.groupby("codigo_ti")["ano"].nunique().ne(len(ANOS)).any():
        raise ValueError("Série temporal incompleta")

    if silver["area_agua_ha"].isna().any():
        raise ValueError("Área nula na Silver")

    logger.info("Validação Silver aprovada")


def construir(raw_path: Path, destino: Path) -> dict:
    """Grava a Silver em `destino` e retorna o relatório de qualidade.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    raw = extrair(raw_path)
    validar_raw(raw)
    silver = transformar(raw)
    validar_silver(raw, silver)

    silver.to_parquet(destino, compression="zstd", index=False)
    pd.testing.assert_frame_equal(silver, pd.read_parquet(destino))

    return {
        "fonte": COLECAO,
        "aba": ABA,
        "registros_raw": len(raw),
        "registros_silver": len(silver),
        "territorios": int(silver["codigo_ti"].nunique()),
        "ano_inicial": int(silver["ano"].min()),
        "ano_final": int(silver["ano"].max()),
        "valores_nulos": int(silver["area_agua_ha"].isna().sum()),
        "valores_zero": int(silver["area_agua_ha"].eq(0).sum()),
        "valores_negativos": int(silver["area_agua_ha"].lt(0).sum()),
        "chave_primaria": ["codigo_ti", "ano"],
        "unidade_area": "hectare",
        "status": "CONCLUIDO",
    }
