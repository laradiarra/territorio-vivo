"""Transformação dos dados brutos da Funai na camada Silver da PoC 001.

Padroniza o schema e os tipos, calcula áreas geodésicas e sinaliza
divergências. Não lê arquivos, não grava dados e não decide o Quality Gate.
"""

import math

import geopandas as gpd
import pandas as pd
from pyproj import CRS

from territorio_vivo.processing.geometry import calculate_area_ha, to_multipolygon


COLUMN_MAPPING = {
    "gid": "id_registro_origem",
    "terrai_cod": "codigo_ti",
    "terrai_nom": "nome_ti",
    "etnia_nome": "etnias",
    "municipio_": "municipios",
    "uf_sigla": "ufs",
    "superficie": "area_informada",
    "fase_ti": "fase_administrativa",
    "modalidade": "modalidade",
    "reestudo_t": "situacao_reestudo",
    "cr": "coordenacao_regional",
    "faixa_fron": "faixa_fronteira",
    "undadm_cod": "codigo_unidade_administrativa",
    "undadm_nom": "nome_unidade_administrativa",
    "undadm_sig": "sigla_unidade_administrativa",
    "dominio_un": "dominio_uniao",
    "data_atual": "data_atualizacao_fonte",
    "epsg": "epsg_origem",
    "geometry": "geometry",
}

TEXT_COLUMNS = [
    "nome_ti", "etnias", "municipios", "ufs", "fase_administrativa",
    "modalidade", "situacao_reestudo", "coordenacao_regional",
    "nome_unidade_administrativa", "sigla_unidade_administrativa",
]

SILVER_COLUMNS = [
    *COLUMN_MAPPING.values(),
    "area_calculada_ha", "diferenca_area_ha", "diferenca_area_pct",
    "diferenca_absoluta_ha", "diferenca_absoluta_pct",
    "flag_area_zerada", "flag_divergencia_area", "flag_outlier_area",
    "flag_data_ausente", "fonte", "metodo_calculo_area",
    "data_processamento", "versao_schema",
]

EXPECTED_CRS = "EPSG:4674"
SCHEMA_VERSION = "0.1.0"
DIVERGENCE_THRESHOLD_PCT = 20.0


def map_boolean(series: pd.Series, mapping: dict) -> pd.Series:
    """Converte códigos de domínio em booleanos, preservando nulos.

    Valores desconhecidos são rejeitados em vez de inventar seu significado.
    """
    unknown = set(series.dropna().unique()) - set(mapping)
    if unknown:
        raise ValueError(f"Valores booleanos não reconhecidos: {unknown}")
    return series.map(mapping).astype("boolean")


def upper_iqr_limit(values: pd.Series) -> float | None:
    """Calcula o limite superior de Tukey: Q3 + 1,5 × IQR.

    Sem valores comparáveis, o limite é indefinido.
    """
    comparable = values.dropna()
    if comparable.empty:
        return None
    q1 = comparable.quantile(0.25)
    q3 = comparable.quantile(0.75)
    return float(q3 + 1.5 * (q3 - q1))


def transform_terras_indigenas(
    raw: gpd.GeoDataFrame,
    *,
    processed_at: pd.Timestamp | None = None,
) -> gpd.GeoDataFrame:
    """Produz uma nova camada Silver sem modificar a entrada.

    Pressupõe a validação Raw pelo Quality Gate. As áreas informadas
    são preservadas quando numéricas; não são substituídas pelas áreas
    calculadas. A comparação em hectares assume a unidade da fonte.
    """
    missing = set(COLUMN_MAPPING) - set(raw.columns)
    if missing:
        raise KeyError(f"Colunas ausentes na fonte: {sorted(missing)}")
    if raw.empty:
        raise ValueError("A fonte não possui registros.")
    if raw.crs is None or not raw.crs.equals(CRS.from_user_input(EXPECTED_CRS)):
        raise ValueError(f"CRS esperado: {EXPECTED_CRS}.")

    # 1. Seleção, cópia e padronização do schema.
    silver = raw[list(COLUMN_MAPPING)].copy().rename(columns=COLUMN_MAPPING)
    for column in TEXT_COLUMNS:
        silver[column] = silver[column].astype("string").str.strip().replace("", pd.NA)
    silver["situacao_reestudo"] = silver["situacao_reestudo"].str.lower()

    # 2. Tipos: identificadores textuais, booleanos e datas.
    silver["codigo_ti"] = silver["codigo_ti"].astype("string").str.strip().replace("", pd.NA)
    silver["codigo_unidade_administrativa"] = (
        silver["codigo_unidade_administrativa"].astype("Int64").astype("string")
    )
    silver["faixa_fronteira"] = map_boolean(
        silver["faixa_fronteira"], {"Sim": True, "Não": False}
    )
    silver["dominio_uniao"] = map_boolean(
        silver["dominio_uniao"], {"t": True, "f": False}
    )
    silver["data_atualizacao_fonte"] = pd.to_datetime(
        silver["data_atualizacao_fonte"], format="%d/%m/%Y", errors="coerce"
    )

    # 3. Geometrias padronizadas sem reprojetar nem alterar os limites.
    silver["geometry"] = silver.geometry.apply(to_multipolygon)
    geod = raw.crs.get_geod()
    silver["area_calculada_ha"] = silver.geometry.apply(
        lambda geom: calculate_area_ha(geom, geod)
    )

    # 4. Comparação de superfícies. Não dividir por zero ou valores inválidos.
    area = pd.to_numeric(silver["area_informada"], errors="coerce").astype("float64")
    area = area.where(area.abs().lt(float("inf")))
    silver["area_informada"] = area
    silver["diferenca_area_ha"] = silver["area_calculada_ha"] - area
    silver["diferenca_area_pct"] = (
        silver["diferenca_area_ha"] / area.where(area.gt(0)) * 100
    )
    silver["diferenca_absoluta_ha"] = silver["diferenca_area_ha"].abs()
    silver["diferenca_absoluta_pct"] = silver["diferenca_area_pct"].abs()

    # 5. Flags: percentuais não avaliáveis permanecem nulos, não False.
    percentage = silver["diferenca_absoluta_pct"].astype("Float64")
    silver["flag_area_zerada"] = area.eq(0)
    silver["flag_divergencia_area"] = percentage.gt(DIVERGENCE_THRESHOLD_PCT)
    limit = upper_iqr_limit(percentage)
    silver["flag_outlier_area"] = (
        percentage.gt(limit)
        if limit is not None
        else pd.Series(pd.NA, index=silver.index, dtype="boolean")
    )
    silver["flag_data_ausente"] = silver["data_atualizacao_fonte"].isna()

    # 6. Metadados. Timestamp único por execução, permitindo testes determinísticos.
    timestamp = pd.Timestamp.now(tz="UTC") if processed_at is None else pd.Timestamp(processed_at)
    if timestamp.tzinfo is None:
        raise ValueError("data_processamento deve possuir fuso horário.")
    silver["fonte"] = "FUNAI"
    silver["metodo_calculo_area"] = "Geodésico - PyProj - GRS 1980"
    silver["data_processamento"] = timestamp.tz_convert("UTC")
    silver["versao_schema"] = SCHEMA_VERSION

    return silver[SILVER_COLUMNS]


def validate_silver(raw: gpd.GeoDataFrame, silver: gpd.GeoDataFrame) -> None:
    """Valida as invariantes da transformação antes da persistência.

    Lança ValueError se registros, CRS, identificadores ou limites
    territoriais tiverem sido comprometidos.
    """
    if list(silver.columns) != SILVER_COLUMNS:
        raise ValueError("Schema Silver inesperado.")
    if len(raw) != len(silver) or not raw.index.equals(silver.index):
        raise ValueError("Quantidade, índice ou ordem dos registros alterados.")
    expected_ids = raw["terrai_cod"].astype("string").str.strip()
    if not silver["codigo_ti"].equals(expected_ids):
        raise ValueError("Identificadores de origem alterados.")
    if silver["codigo_ti"].isna().any() or not silver["codigo_ti"].is_unique:
        raise ValueError("Identificadores ausentes ou duplicados.")
    if raw.crs != silver.crs:
        raise ValueError("CRS alterado.")
    if (
        silver.geometry.isna().any()
        or silver.geometry.is_empty.any()
        or not silver.geometry.is_valid.all()
        or not silver.geom_type.eq("MultiPolygon").all()
    ):
        raise ValueError("Geometrias Silver inválidas.")
    if not silver.geometry.geom_equals(raw.geometry).all():
        raise ValueError("Limites territoriais alterados.")
    if not silver["area_calculada_ha"].map(
        lambda value: math.isfinite(value) and value > 0
    ).all():
        raise ValueError("Áreas calculadas não finitas ou não positivas.")
