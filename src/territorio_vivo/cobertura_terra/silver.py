"""Silver da PoC 004: legenda, manifesto e qualidade dos rasters de entrada.

Os GeoTIFFs não são copiados: o manifesto os identifica por caminho e SHA-256.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.geoparquet import read_geoparquet
from territorio_vivo.storage.lineage import write_json

from . import raster
from .contrato import (
    COLECAO,
    DIM_CLASSES_FILE,
    MANIFESTO_FILE,
    SILVER_REPORT,
    ZONAS,
)

logger = logging.getLogger(__name__)

_COLUNAS_LEGENDA = {
    "class_id": "classe_id",
    "class_name_pt_br": "nome_classe",
    "class_name_en": "nome_classe_en",
    "hex_code": "cor",
}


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


def ler_legenda(path: Path) -> pd.DataFrame:
    legenda = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    faltantes = set(_COLUNAS_LEGENDA) - set(legenda.columns)
    if faltantes:
        raise QualityError(f"Colunas ausentes na legenda: {sorted(faltantes)}")
    dim = legenda[list(_COLUNAS_LEGENDA)].rename(columns=_COLUNAS_LEGENDA)
    if dim.empty or dim.isna().any().any():
        raise QualityError("Legenda vazia ou com valores nulos")
    ids = pd.to_numeric(dim["classe_id"], errors="coerce")
    if ids.isna().any() or (ids % 1 != 0).any() or not ids.between(1, 32_767).all():
        raise QualityError("Identificador de classe inválido na legenda")
    if ids.duplicated().any():
        raise QualityError("Identificador de classe duplicado na legenda")
    if not dim["cor"].map(lambda c: bool(re.fullmatch(r"#[0-9a-fA-F]{6}", str(c)))).all():
        raise QualityError("Cor fora do formato #RRGGBB na legenda")
    dim["classe_id"] = ids.astype("int16")
    texto = ["nome_classe", "nome_classe_en", "cor"]
    dim[texto] = dim[texto].astype("string")
    return dim.sort_values("classe_id").reset_index(drop=True)


def inventariar(path: Path, classes_conhecidas: set[int]) -> dict:
    """Conta os valores do raster inteiro e reprova classes fora da legenda."""
    valores, validos = raster.ler_banda(path)
    classes, contagens = np.unique(valores[validos], return_counts=True)
    desconhecidas = sorted(int(c) for c in classes if int(c) not in classes_conhecidas)
    if desconhecidas:
        raise QualityError(f"Classes ausentes da legenda em {path.name}: {desconhecidas}")
    return {
        "pixels_validos": int(validos.sum()),
        "pixels_sem_dados": int(validos.size - validos.sum()),
        "pixels_por_classe": {str(int(c)): int(n) for c, n in zip(classes, contagens)},
    }


def qualidade_area(
    path: Path,
    mascaras: dict[str, np.ndarray],
    tolerancia_pct: float,
) -> dict:
    """Mede o NoData dentro da área de estudo e aplica a tolerância."""
    _, validos = raster.ler_banda(path)
    zonas = {}
    for zona in ZONAS:
        total = int(mascaras[zona].sum())
        sem_dados = int((mascaras[zona] & ~validos).sum())
        zonas[zona] = {"pixels": total, "pixels_sem_dados": sem_dados}
    total = sum(z["pixels"] for z in zonas.values())
    sem_dados = sum(z["pixels_sem_dados"] for z in zonas.values())
    if total == 0 or sem_dados == total:
        raise QualityError(f"Nenhum pixel válido na área de estudo em {path.name}")
    percentual = sem_dados / total * 100
    if percentual > tolerancia_pct:
        raise QualityError(
            f"{path.name}: {percentual:.4f}% da área de estudo sem dados "
            f"({sem_dados} pixels), acima da tolerância de {tolerancia_pct}%. "
            "Confira o recorte ou informe --tolerancia-sem-dados."
        )
    return {"zonas": zonas, "percentual_sem_dados": percentual}


def construir(
    *,
    rasters: dict[int, Path],
    legenda_path: Path,
    ti_path: Path,
    codigo_ti: str,
    buffer_m: float,
    tolerancia_sem_dados_pct: float,
    fontes: dict[Path, dict],
    execucao: dict,
    destino: Path,
) -> dict:
    """Grava a Silver em `destino` e retorna o relatório de qualidade.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    dim = ler_legenda(legenda_path)
    anos = sorted(rasters)

    grades = {}
    for ano in anos:
        grades[ano] = raster.ler_grade(rasters[ano])
        raster.validar_grade(grades[ano], str(ano))
    grade = grades[anos[0]]
    compatibilidade = raster.exigir_compatibilidade(grade, grades[anos[-1]])

    ti = carregar_territorio(ti_path, codigo_ti)
    area = raster.construir_area_estudo(ti.geometry, buffer_m, grade.crs)
    raster.exigir_cobertura(grade, area)
    mascaras = raster.mascaras_zonais(area, grade)

    classes = set(dim["classe_id"].astype(int))
    por_ano = {
        str(ano): {
            **inventariar(rasters[ano], classes),
            "area_estudo": qualidade_area(rasters[ano], mascaras, tolerancia_sem_dados_pct),
        }
        for ano in anos
    }

    dim.to_parquet(destino / DIM_CLASSES_FILE, compression="zstd", index=False)
    pd.testing.assert_frame_equal(dim, pd.read_parquet(destino / DIM_CLASSES_FILE))

    write_json(destino / MANIFESTO_FILE, {
        **execucao,
        "colecao": COLECAO,
        "rasters": [
            {"ano": ano, **fontes[rasters[ano]], **grades[ano].descrever()} for ano in anos
        ],
        "legenda": fontes[legenda_path],
    })
    relatorio = {
        **execucao,
        "compatibilidade_grades": compatibilidade,
        "area_estudo_coberta_pelo_recorte": True,
        "crs_metrico": area.crs_metrico,
        "classes_na_legenda": len(dim),
        "anos": por_ano,
        "fontes": list(fontes.values()),
        "status": "CONCLUIDO",
    }
    write_json(destino / SILVER_REPORT, relatorio)
    return relatorio
