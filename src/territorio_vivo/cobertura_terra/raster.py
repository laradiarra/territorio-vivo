"""Operações espaciais e raster da PoC 004.

Não conhece caminhos padrão, camadas nem a orquestração.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from affine import Affine
from pyproj import CRS
from rasterio.features import geometry_mask
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from territorio_vivo.quality.errors import QualityError

from .contrato import (
    CATEGORIAS_MUDANCA,
    CLASSE_MANTIDA,
    ENTORNO,
    INTERIOR,
    M2_POR_HA,
    MUDANCA_SEM_DADOS,
    MUDANCAS_DESTACADAS,
    OUTRAS_TRANSICOES,
)

# Assinaturas TIFF e BigTIFF, little e big endian.
_ASSINATURAS_TIFF = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")


@dataclass(frozen=True)
class Grade:
    """Metadados que definem a grade e a codificação de um raster."""

    crs: CRS
    transform: Affine
    largura: int
    altura: int
    bandas: int
    tipo: str
    nodata: float | None
    compressao: str | None

    @property
    def shape(self) -> tuple[int, int]:
        return self.altura, self.largura

    @property
    def limites(self) -> tuple[float, float, float, float]:
        # Sem rotação (b = d = 0, exigido em validar_grade).
        t = self.transform
        x0, y0 = t.c, t.f
        x1, y1 = t.c + self.largura * t.a, t.f + self.altura * t.e
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    def descrever(self) -> dict:
        return {
            "crs": self.crs.to_string(),
            "largura": self.largura,
            "altura": self.altura,
            "bandas": self.bandas,
            "tipo": self.tipo,
            "nodata": self.nodata,
            "compressao": self.compressao,
            "transformacao": list(self.transform)[:6],
            "limites": list(self.limites),
        }


@dataclass(frozen=True)
class AreaEstudo:
    """Território e área com buffer, ambos no CRS dos rasters."""

    territorio: BaseGeometry
    total: BaseGeometry
    crs_metrico: str
    buffer_m: float


@contextmanager
def abrir_geotiff(path: Path):
    """Abre somente GeoTIFF.

    A assinatura é conferida antes de acionar o GDAL, que escolhe o driver pelo
    conteúdo: um VRT disfarçado poderia ler outros arquivos ou acessar a rede.
    """
    with Path(path).open("rb") as stream:
        if stream.read(4) not in _ASSINATURAS_TIFF:
            raise QualityError(f"Arquivo não é um GeoTIFF: {path}")
    with rasterio.open(path, driver="GTiff") as src:
        yield src


def ler_grade(path: Path) -> Grade:
    with abrir_geotiff(path) as src:
        if src.crs is None:
            raise QualityError(f"Raster sem CRS: {path}")
        return Grade(
            crs=CRS.from_user_input(src.crs),
            transform=src.transform,
            largura=src.width,
            altura=src.height,
            bandas=src.count,
            tipo=src.dtypes[0],
            nodata=src.nodata,
            compressao=src.compression.value if src.compression else None,
        )


def validar_grade(grade: Grade, nome: str) -> None:
    t = grade.transform
    problemas = []
    if grade.bandas != 1:
        problemas.append(f"esperada banda única, encontradas {grade.bandas}")
    if not np.issubdtype(np.dtype(grade.tipo), np.integer):
        problemas.append(f"classes devem ser inteiras, tipo {grade.tipo}")
    if grade.nodata is None:
        problemas.append("NoData não declarado")
    if not grade.crs.is_geographic:
        problemas.append("CRS deve ser geográfico (longitude e latitude)")
    if t.b != 0 or t.d != 0 or t.a <= 0 or t.e >= 0:
        problemas.append("grade deve ser orientada ao norte, sem rotação")
    if problemas:
        raise QualityError(f"Raster {nome} fora do contrato: {'; '.join(problemas)}")


def comparar_grades(a: Grade, b: Grade) -> dict[str, bool]:
    return {
        "mesmo_crs": a.crs == b.crs,
        "mesmas_dimensoes": a.shape == b.shape,
        "mesma_resolucao": (a.transform.a, a.transform.e) == (b.transform.a, b.transform.e),
        "mesma_transformacao": a.transform == b.transform,
        "mesmos_limites": a.limites == b.limites,
    }


def exigir_compatibilidade(a: Grade, b: Grade) -> dict[str, bool]:
    checagens = comparar_grades(a, b)
    falhas = [nome for nome, ok in checagens.items() if not ok]
    if falhas:
        raise QualityError(f"Grades raster incompatíveis: {', '.join(falhas)}")
    return checagens


def ler_banda(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Retorna os valores e a máscara de pixels válidos (não NoData)."""
    with abrir_geotiff(path) as src:
        return src.read(1), src.read_masks(1) > 0


def area_por_linha_m2(grade: Grade) -> np.ndarray:
    """Área geodésica de um pixel em cada linha, no elipsoide do CRS.

    Em grade geográfica alinhada, pixels da mesma linha têm a mesma área.
    """
    geod = grade.crs.get_geod()
    areas = np.empty(grade.altura)
    t = grade.transform
    x0, x1 = t.c, t.c + t.a
    for linha in range(grade.altura):
        y0, y1 = t.f + linha * t.e, t.f + (linha + 1) * t.e
        area, _ = geod.polygon_area_perimeter([x0, x1, x1, x0], [y0, y0, y1, y1])
        areas[linha] = abs(area)
    return areas


def construir_area_estudo(
    territorio: gpd.GeoSeries, buffer_m: float, crs_raster: CRS
) -> AreaEstudo:
    """Aplica o buffer no UTM local e leva as geometrias ao CRS do raster."""
    crs_metrico = territorio.estimate_utm_crs()
    total = territorio.to_crs(crs_metrico).buffer(buffer_m).to_crs(crs_raster)
    return AreaEstudo(
        territorio=territorio.to_crs(crs_raster).iloc[0],
        total=total.iloc[0],
        crs_metrico=crs_metrico.to_string(),
        buffer_m=buffer_m,
    )


def exigir_cobertura(grade: Grade, area: AreaEstudo) -> None:
    """Interrompe se a extensão do raster não contiver toda a área de estudo."""
    extensao = box(*grade.limites)
    if extensao.covers(area.total):
        return
    oeste, sul, leste, norte = grade.limites
    a_oeste, a_sul, a_leste, a_norte = area.total.bounds
    faltas = {
        "oeste": oeste - a_oeste,
        "sul": sul - a_sul,
        "leste": a_leste - leste,
        "norte": a_norte - norte,
    }
    detalhe = ", ".join(f"{lado} {falta:.6f}°" for lado, falta in faltas.items() if falta > 0)
    fora = area.total.difference(extensao).area / area.total.area * 100
    situacao = "não cobre" if not extensao.intersects(area.total) else "cobre parcialmente"
    raise QualityError(
        f"O raster {situacao} a área de estudo: {fora:.4f}% fora do recorte "
        f"(falta em: {detalhe}). Exporte um recorte que contenha o território e o buffer."
    )


def mascaras_zonais(area: AreaEstudo, grade: Grade) -> dict[str, np.ndarray]:
    """Rasteriza pelo centro do pixel; o entorno exclui o interior por construção."""

    def rasterizar(geometria: BaseGeometry) -> np.ndarray:
        return geometry_mask(
            [geometria],
            out_shape=grade.shape,
            transform=grade.transform,
            invert=True,
            all_touched=False,
        )

    interior = rasterizar(area.territorio)
    return {INTERIOR: interior, ENTORNO: rasterizar(area.total) & ~interior}


def estatistica_zonal(
    valores: np.ndarray, selecao: np.ndarray, areas_linha: np.ndarray
) -> dict[int, tuple[int, float]]:
    """Classe -> (quantidade de pixels, área em hectares)."""
    pesos = np.broadcast_to(areas_linha[:, None], valores.shape)[selecao]
    classes, indices, contagens = np.unique(
        valores[selecao], return_inverse=True, return_counts=True
    )
    areas = np.bincount(indices, weights=pesos, minlength=len(classes))
    return {
        int(c): (int(n), float(a) / M2_POR_HA)
        for c, n, a in zip(classes, contagens, areas)
    }


def transicoes(
    origem: np.ndarray, destino: np.ndarray, selecao: np.ndarray, areas_linha: np.ndarray
) -> list[tuple[int, int, int, float]]:
    """(classe de origem, classe de destino, pixels, hectares) observados."""
    pesos = np.broadcast_to(areas_linha[:, None], origem.shape)[selecao]
    # Chave composta reversível para inteiros de 16 bits.
    base = 1 << 16
    chaves = origem[selecao].astype(np.int64) * base + destino[selecao].astype(np.int64)
    unicas, indices, contagens = np.unique(chaves, return_inverse=True, return_counts=True)
    areas = np.bincount(indices, weights=pesos, minlength=len(unicas))
    return [
        (int(chave) // base, int(chave) % base, int(n), float(a) / M2_POR_HA)
        for chave, n, a in zip(unicas, contagens, areas)
    ]


def mapa_mudancas(
    origem: np.ndarray, destino: np.ndarray, selecao: np.ndarray
) -> np.ndarray:
    mapa = np.full(origem.shape, MUDANCA_SEM_DADOS, dtype=np.uint8)
    mapa[selecao & (origem == destino)] = CLASSE_MANTIDA
    mapa[selecao & (origem != destino)] = OUTRAS_TRANSICOES
    for codigo, (de, para) in MUDANCAS_DESTACADAS.items():
        mapa[selecao & (origem == de) & (destino == para)] = codigo
    return mapa


def gravar_mapa(path: Path, mapa: np.ndarray, grade: Grade, tags: dict[str, str]) -> None:
    """Grava o mapa na grade original e confere a leitura."""
    perfil = {
        "driver": "GTiff",
        "width": grade.largura,
        "height": grade.altura,
        "count": 1,
        "dtype": "uint8",
        "crs": grade.crs.to_wkt(),
        "transform": grade.transform,
        "nodata": MUDANCA_SEM_DADOS,
        "compress": "lzw",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }
    with rasterio.open(path, "w", **perfil) as dst:
        # A paleta altera a interpretação fotométrica: precisa preceder os pixels.
        dst.write_colormap(1, {c: cor for c, (_, cor) in CATEGORIAS_MUDANCA.items()})
        dst.write(mapa, 1)
        dst.update_tags(
            **tags,
            **{f"categoria_{c}": rotulo for c, (rotulo, _) in CATEGORIAS_MUDANCA.items()},
        )
    with rasterio.open(path) as src:
        if src.transform != grade.transform or not np.array_equal(src.read(1), mapa):
            raise QualityError("GeoTIFF de mudanças divergente após a gravação")
