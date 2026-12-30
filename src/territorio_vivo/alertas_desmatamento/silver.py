"""Silver da PoC 005: extração por bounding box, padronização e qualidade.

Materializa somente os candidatos do recorte solicitado (todos os anos), nunca
a base nacional.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
from pyproj import CRS

from territorio_vivo.ingestion.extract import (
    SHAPEFILE_DRIVER,
    check_shapefile_signature,
    read_shapefile,
)
from territorio_vivo.processing.geometry import to_multipolygon
from territorio_vivo.processing.zonas import carregar_territorio, construir_area_estudo
from territorio_vivo.quality.errors import QualityError
from territorio_vivo.quality.gate import enforce_quality_gate
from territorio_vivo.quality.report import build_quality_report
from territorio_vivo.quality.results import quality_result
from territorio_vivo.quality.rules import (
    check_completeness,
    check_crs,
    check_geometry_types,
    check_geometry_validity,
    check_positive_values,
    check_uniqueness,
)
from territorio_vivo.storage.geoparquet import write_geoparquet
from territorio_vivo.storage.lineage import fingerprint, write_json

from .contrato import (
    COLUNAS_DATA,
    COLUNAS_FONTE,
    COLUNAS_SILVER,
    COLUNAS_TEXTO,
    CRS_AREA,
    CRS_FONTE,
    DIVERGENCIA_AREA_PCT,
    FONTE,
    M2_POR_HA,
    SILVER_FILE,
    SILVER_REPORT,
)

logger = logging.getLogger(__name__)

_OBRIGATORIAS = [
    "codigo_alerta", "ano_deteccao", "data_deteccao", "data_publicacao", "area_informada_ha",
]


def versao_fonte(path: Path) -> str | None:
    """Carimbo da exportação presente no nome do arquivo (AAAAMMDD-HHMM)."""
    achado = re.search(r"_(\d{8}-\d{4})(?:_|$)", path.stem)
    if not achado:
        return None
    try:
        return datetime.strptime(achado[1], "%Y%m%d-%H%M").isoformat(timespec="minutes")
    except ValueError:
        return None


def inspecionar_fonte(path: Path) -> dict:
    """Metadados da fonte, sem carregar as feições."""
    check_shapefile_signature(path)
    info = pyogrio.read_info(path)
    if info["driver"] != SHAPEFILE_DRIVER:
        raise QualityError(f"Driver inesperado para {path}: {info['driver']}")
    if info["crs"] is None or not CRS.from_user_input(info["crs"]).equals(CRS_FONTE):
        raise QualityError(f"CRS da fonte deve ser {CRS_FONTE}, encontrado {info['crs']}")
    faltantes = set(COLUNAS_FONTE) - set(info["fields"])
    if faltantes:
        raise QualityError(f"Colunas ausentes na fonte: {sorted(faltantes)}")
    return {
        "feicoes_nacionais": int(info["features"]),
        "crs": CRS_FONTE,
        "encoding": str(info["encoding"]),
        "versao_fonte": versao_fonte(path),
    }


def padronizar(bruto: gpd.GeoDataFrame, versao: str | None) -> gpd.GeoDataFrame:
    """Renomeia e tipa os campos. Não corrige nem descarta registros."""
    dados = bruto[[*COLUNAS_FONTE, "geometry"]].rename(columns=COLUNAS_FONTE).copy()
    for coluna in ("codigo_alerta", "ano_deteccao"):
        numeros = pd.to_numeric(dados[coluna], errors="coerce")
        if (numeros.dropna() % 1 != 0).any():
            raise QualityError(f"Valores não inteiros em {coluna}")
        dados[coluna] = numeros.astype("Int64")
    dados["area_informada_ha"] = pd.to_numeric(
        dados["area_informada_ha"], errors="coerce"
    ).astype("float64")
    for coluna in COLUNAS_TEXTO:
        dados[coluna] = dados[coluna].astype("string").str.strip().replace("", pd.NA)
    for coluna in COLUNAS_DATA:
        dados[coluna] = pd.to_datetime(dados[coluna], errors="coerce").astype("datetime64[ms]")
    dados["versao_fonte"] = pd.Series(versao, index=dados.index, dtype="string")
    return dados


def _regra(rule_id, descricao, severidade, avaliados, violacoes, dimensao="Consistency"):
    return quality_result(rule_id, dimensao, descricao, severidade, avaliados, int(violacoes))


def avaliar(dados: gpd.GeoDataFrame) -> pd.DataFrame:
    """Regras genéricas do projeto mais as específicas dos alertas."""
    codigos = dados["codigo_alerta"]
    detec, publi = dados["data_deteccao"], dados["data_publicacao"]
    antes, depois = dados["data_imagem_anterior"], dados["data_imagem_posterior"]
    com_datas = detec.notna() & publi.notna()
    com_imagens = antes.notna() & depois.notna()
    com_ano = dados["ano_deteccao"].notna() & detec.notna()
    return build_quality_report([
        check_geometry_validity(dados),
        check_uniqueness(dados, "codigo_alerta"),
        check_completeness(dados, _OBRIGATORIAS),
        check_positive_values(dados, "area_informada_ha"),
        check_crs(dados, CRS_FONTE),
        check_geometry_types(dados, ["Polygon", "MultiPolygon"]),
        _regra("TV-AL-001", "Identificador do alerta positivo.", "ERROR",
               codigos.notna().sum(), (codigos.dropna() <= 0).sum(), "Validity"),
        _regra("TV-AL-002", "Ano de detecção igual ao ano da data de detecção.", "ERROR",
               com_ano.sum(),
               (dados.loc[com_ano, "ano_deteccao"] != detec[com_ano].dt.year).sum()),
        _regra("TV-AL-003", "Publicação não anterior à detecção.", "WARNING",
               com_datas.sum(), (publi[com_datas] < detec[com_datas]).sum()),
        _regra("TV-AL-004", "Imagem anterior não posterior à imagem seguinte.", "WARNING",
               com_imagens.sum(), (antes[com_imagens] > depois[com_imagens]).sum()),
    ])


def aplicar_qualidade(dados: gpd.GeoDataFrame) -> list[dict]:
    """Aplica o Quality Gate. Recorte sem candidatos não é falha de qualidade."""
    relatorio = avaliar(dados)
    regras = [
        {chave: None if pd.isna(valor) else valor for chave, valor in linha.items()}
        for linha in relatorio.astype(object).to_dict("records")
    ]
    if len(dados):
        falhas = relatorio.loc[relatorio["status"] == "FAIL"]
        if len(falhas):
            detalhe = "; ".join(
                f"{r.rule_id} {r.description} ({r.violations})" for r in falhas.itertuples()
            )
            logger.error("Regras reprovadas: %s", detalhe)
        enforce_quality_gate(relatorio, required_rules=relatorio["rule_id"].tolist())
    return regras


def calcular_area_ha(geometrias: gpd.GeoSeries) -> np.ndarray:
    return shapely.area(geometrias.to_crs(CRS_AREA).to_numpy()) / M2_POR_HA


def construir(
    *,
    fonte_path: Path,
    ti_path: Path,
    codigo_ti: str,
    buffer_m: float,
    fontes: dict[Path, dict],
    execucao: dict,
    destino: Path,
) -> dict:
    """Grava a Silver do recorte em `destino` e retorna o relatório de qualidade.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    metadados = inspecionar_fonte(fonte_path)
    ti = carregar_territorio(ti_path, codigo_ti)
    area = construir_area_estudo(ti.geometry, buffer_m, CRS.from_user_input(CRS_FONTE))
    bbox = tuple(float(v) for v in area.total.bounds)

    logger.info("Silver | extraindo por bounding box")
    bruto = read_shapefile(fonte_path, bbox=bbox)
    dados = padronizar(bruto, metadados["versao_fonte"])
    logger.info("Silver | %d candidatos de %d feições", len(dados), metadados["feicoes_nacionais"])

    regras = aplicar_qualidade(dados)
    if len(dados):
        dados["geometry"] = dados.geometry.apply(to_multipolygon)
    dados["area_calculada_ha"] = calcular_area_ha(dados.geometry)
    dados = gpd.GeoDataFrame(
        dados[COLUNAS_SILVER], geometry="geometry", crs=CRS_FONTE
    ).sort_values("codigo_alerta", kind="stable").reset_index(drop=True)

    arquivo = write_geoparquet(dados, destino / SILVER_FILE)

    informada = dados["area_informada_ha"].where(dados["area_informada_ha"] > 0)
    divergencia = (dados["area_calculada_ha"] / informada - 1).abs() * 100
    publicacao = dados["data_publicacao"].max()
    relatorio = {
        **execucao,
        "fonte": FONTE,
        **metadados,
        "data_publicacao_maxima_candidatos": (
            None if pd.isna(publicacao) else publicacao.date().isoformat()
        ),
        "escopo_espacial": {
            "descricao": (
                "Somente feições que intersectam a caixa envolvente do território com o "
                "entorno. Não representa a base nacional."
            ),
            "codigo_ti": codigo_ti,
            "buffer_m": buffer_m,
            "crs_buffer": area.crs_metrico,
            "bbox": list(bbox),
        },
        "crs_area": CRS_AREA,
        "candidatos": len(dados),
        "candidatos_por_ano": {
            str(ano): int(n)
            for ano, n in dados["ano_deteccao"].value_counts().sort_index().items()
        },
        "area_calculada_vs_informada": {
            "divergencia_maxima_pct": (
                None if divergencia.isna().all() else float(divergencia.max())
            ),
            "limite_aviso_pct": DIVERGENCIA_AREA_PCT,
            "acima_do_limite": int((divergencia > DIVERGENCIA_AREA_PCT).sum()),
        },
        "qualidade": regras,
        "sha256_silver": fingerprint(arquivo, use_hash=True)["sha256"],
        "fontes": list(fontes.values()),
        "status": "CONCLUIDO",
    }
    write_json(destino / SILVER_REPORT, relatorio)
    return relatorio
