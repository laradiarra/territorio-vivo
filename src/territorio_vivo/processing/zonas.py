"""Recorte territorial compartilhado: seleção da TI e zonas de estudo.

Usado pelas análises de interior e entorno. Não conhece pipelines, camadas de
saída nem caminhos padrão.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import shapely
from pyproj import CRS
from shapely.geometry.base import BaseGeometry

from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.geoparquet import read_geoparquet

INTERIOR = "interior"
ENTORNO = "entorno"
ZONAS = (INTERIOR, ENTORNO)

CRS_AREA = "EPSG:6933"  # projeção equivalente (preserva área)
M2_POR_HA = 10_000
# Abaixo disso, a sobreposição entre TIs vizinhas é ruído de digitalização dos limites.
SOBREPOSICAO_MINIMA_HA = 1.0


@dataclass(frozen=True)
class AreaEstudo:
    """Território e área com buffer, ambos no CRS dos dados analisados."""

    territorio: BaseGeometry
    total: BaseGeometry
    crs_metrico: str
    buffer_m: float


def carregar_territorio(ti_path: Path, codigo_ti: str) -> gpd.GeoDataFrame:
    """Seleciona exatamente um território da Silver territorial pelo código."""
    tis = read_geoparquet(ti_path)
    faltantes = {"codigo_ti", "nome_ti", "geometry"} - set(tis.columns)
    if faltantes:
        raise QualityError(f"Silver territorial sem as colunas: {sorted(faltantes)}")
    selecao = tis.loc[tis["codigo_ti"].astype("string") == codigo_ti]
    if len(selecao) != 1:
        raise QualityError(
            f"Esperado um território com código {codigo_ti}, encontrados {len(selecao)}"
        )
    geometria = selecao.geometry.iloc[0]
    if selecao.crs is None:
        raise QualityError("Silver territorial sem CRS")
    if geometria is None or geometria.is_empty or not geometria.is_valid:
        raise QualityError(f"Geometria ausente, vazia ou inválida na TI {codigo_ti}")
    return selecao


def construir_area_estudo(
    territorio: gpd.GeoSeries, buffer_m: float, crs_destino: CRS
) -> AreaEstudo:
    """Aplica o buffer no UTM local e leva as geometrias ao CRS dos dados."""
    crs_metrico = territorio.estimate_utm_crs()
    total = territorio.to_crs(crs_metrico).buffer(buffer_m).to_crs(crs_destino)
    return AreaEstudo(
        territorio=territorio.to_crs(crs_destino).iloc[0],
        total=total.iloc[0],
        crs_metrico=crs_metrico.to_string(),
        buffer_m=buffer_m,
    )


def sobreposicao_outras_tis(
    ti_path: Path, codigo_ti: str, entorno: BaseGeometry, crs: CRS
) -> tuple[dict, BaseGeometry]:
    """Mede quanto do entorno está sobre outras terras indígenas.

    `entorno` vem no `crs` informado. Retorna o resumo serializável e a união das
    partes sobrepostas em CRS_AREA, para o chamador cruzar com os próprios dados.
    """
    tis = read_geoparquet(ti_path)
    alvo = gpd.GeoSeries([entorno], crs=crs).to_crs(CRS_AREA).iloc[0]
    # Só as TIs no retângulo do entorno são reprojetadas e intersectadas.
    xmin, ymin, xmax, ymax = gpd.GeoSeries([entorno], crs=crs).to_crs(tis.crs).total_bounds
    vizinhas = tis.cx[xmin:xmax, ymin:ymax]
    outras = vizinhas.loc[vizinhas["codigo_ti"].astype("string") != codigo_ti]
    geometrias = shapely.make_valid(outras.geometry.to_crs(CRS_AREA).to_numpy())
    partes = shapely.intersection(geometrias, alvo)
    areas = shapely.area(partes) / M2_POR_HA
    relevantes = areas >= SOBREPOSICAO_MINIMA_HA
    uniao = shapely.union_all(partes[relevantes])
    territorios = sorted(
        (
            {"codigo_ti": str(codigo), "nome_ti": str(nome), "area_ha": float(area)}
            for codigo, nome, area in zip(
                outras["codigo_ti"][relevantes], outras["nome_ti"][relevantes], areas[relevantes]
            )
        ),
        key=lambda item: -item["area_ha"],
    )
    resumo = {
        "area_ha": float(uniao.area) / M2_POR_HA,
        "percentual_entorno": float(uniao.area / alvo.area * 100),
        "area_minima_ha": SOBREPOSICAO_MINIMA_HA,
        "territorios": territorios,
    }
    return resumo, uniao


def nome_analise(codigo_ti: str, ano_inicial: int, ano_final: int, buffer_m: float) -> str:
    """Pasta da análise: parâmetros diferentes não sobrescrevem uns aos outros."""
    distancia = f"{buffer_m:f}".rstrip("0").rstrip(".")
    return f"ti_{codigo_ti}_{ano_inicial}_{ano_final}_buffer_{distancia}m"
