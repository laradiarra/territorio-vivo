"""Regras de qualidade dos dados do Território Vivo.

Identifica violações e delega a padronização dos resultados.
Não transforma os dados nem controla o fluxo do pipeline.
"""
import geopandas as gpd
import pandas as pd
from pyproj import CRS

from territorio_vivo.quality.results import quality_result


def check_geometry_validity(gdf: gpd.GeoDataFrame) -> dict:
    """Avalia geometrias ausentes, vazias ou inválidas."""
    # Combina as condições para contar cada registro apenas uma vez.
    missing = gdf.geometry.isna()
    empty = gdf.geometry.is_empty
    invalid = ~gdf.geometry.is_valid
    violation_mask = missing | empty | invalid
    return quality_result(
        rule_id="TV-DQ-001",
        dimension="Validity",
        description="Geometrias válidas, presentes e não vazias.",
        severity="ERROR",
        evaluated=len(gdf),
        violations=int(violation_mask.sum()),
    )


def check_uniqueness(df: pd.DataFrame, column: str) -> dict:
    """Avalia unicidade, excluindo valores nulos da avaliação.

    Conta todas as ocorrências duplicadas. Não modifica os dados.
    Lança KeyError quando a coluna não existe.
    """
    if column not in df.columns:
        raise KeyError(f"Coluna não encontrada: {column}")
    # A completude é avaliada separadamente.
    valid_values = df[column].dropna()
    violation_mask = valid_values.duplicated(keep=False)
    return quality_result(
        rule_id="TV-DQ-002",
        dimension="Uniqueness",
        description=f"Valores únicos na coluna {column}.",
        severity="ERROR",
        evaluated=len(valid_values),
        violations=int(violation_mask.sum()),
    )


def check_completeness(
    df: pd.DataFrame,
    columns: list[str],
    *,
    rule_id: str = "TV-DQ-003",
    severity: str = "ERROR",
) -> dict:
    """Avalia registros com campos obrigatórios nulos ou vazios.

    Lança ValueError se a lista estiver vazia e KeyError se uma
    coluna não existir. Não modifica os dados originais.
    Os metadados permitem reutilizar a regra em diferentes avaliações.
    """
    if not columns:
        raise ValueError("Informe pelo menos uma coluna.")
    missing_columns = [column for column in columns if column not in df.columns]
    if missing_columns:
        raise KeyError(f"Colunas não encontradas: {missing_columns}")
    required_fields = df[columns]
    missing = required_fields.isna()
    # Garante máscara booleana inclusive para bases vazias.
    blank = (
        required_fields.astype("string")
        .apply(lambda column: column.str.strip().eq(""))
        .fillna(False)
        .astype(bool)
    )
    # Cada linha incompleta representa uma única violação.
    violation_mask = (missing | blank).any(axis=1)
    return quality_result(
        rule_id=rule_id,
        dimension="Completeness",
        description=f"Campos obrigatórios preenchidos: {', '.join(columns)}.",
        severity=severity,
        evaluated=len(df),
        violations=int(violation_mask.sum()),
    )


def check_positive_values(df: pd.DataFrame, column: str) -> dict:
    """TV-DQ-004: avalia valores numéricos, finitos e positivos.

    Nulos, valores não numéricos, infinitos, zeros e negativos
    são violações. Severidade WARNING.
    """
    # Converte valores interpretáveis; entradas inválidas viram nulos.
    values = pd.to_numeric(df[column], errors="coerce")
    valid = values.gt(0) & values.lt(float("inf"))
    violations = int((~valid.fillna(False)).sum())
    return quality_result(
        rule_id="TV-DQ-004", dimension="Validity",
        description=f"Valores finitos e positivos em {column}.",
        severity="WARNING", evaluated=len(values), violations=violations,
    )


def check_crs(gdf: gpd.GeoDataFrame, expected_crs: str) -> dict:
    """TV-DQ-005: avalia o CRS do conjunto de dados.

    Severidade ERROR. A unidade de avaliação é o conjunto de dados.
    """
    # Compara objetos CRS, não apenas suas representações textuais.
    expected = CRS.from_user_input(expected_crs)
    valid = gdf.crs is not None and gdf.crs.equals(expected)
    return quality_result(
        rule_id="TV-DQ-005", dimension="Consistency",
        description=f"CRS esperado: {expected_crs}.",
        severity="ERROR", evaluated=1, violations=int(not valid),
    )


def check_date_format(df: pd.DataFrame, column: str, date_format: str) -> dict:
    """TV-DQ-007: avalia datas não nulas no formato esperado.

    Severidade WARNING. Valores nulos são tratados pela completude.
    """
    # Nulos são responsabilidade da regra de completude.
    values = df[column].dropna()
    parsed = pd.to_datetime(values, format=date_format, errors="coerce")
    return quality_result(
        rule_id="TV-DQ-007", dimension="Validity",
        description=f"Datas interpretáveis em {column}: {date_format}.",
        severity="WARNING", evaluated=len(values),
        violations=int(parsed.isna().sum()),
    )


def check_geometry_types(gdf: gpd.GeoDataFrame, allowed_types: list[str]) -> dict:
    """TV-DQ-008: avalia tipos geométricos permitidos.

    Severidade ERROR. Desconsidera geometrias ausentes.
    """
    if not allowed_types:
        raise ValueError("Informe pelo menos um tipo geométrico.")
    # A ausência de geometria é avaliada pela TV-DQ-001.
    geometries = gdf.geometry[gdf.geometry.notna()]
    violations = int((~geometries.geom_type.isin(allowed_types)).sum())
    return quality_result(
        rule_id="TV-DQ-008", dimension="Consistency",
        description=f"Tipos permitidos: {', '.join(allowed_types)}.",
        severity="ERROR", evaluated=len(geometries), violations=violations,
    )
