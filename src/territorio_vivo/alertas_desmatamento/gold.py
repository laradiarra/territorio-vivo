"""Gold da PoC 005: interseções exatas, indicadores, série anual e vetores."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import CRS

from territorio_vivo.processing.zonas import (
    carregar_territorio,
    construir_area_estudo,
    sobreposicao_outras_tis,
)
from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.geoparquet import read_geoparquet, write_geoparquet
from territorio_vivo.storage.lineage import fingerprint

from .contrato import (
    AREA_MINIMA_M2,
    CRS_AREA,
    CRS_FONTE,
    ENTORNO,
    FONTE,
    INDICADORES_FILE,
    INTERIOR,
    INTERSECOES_FILE,
    M2_POR_HA,
    SERIE_FILE,
    SILVER_FILE,
    SILVER_REPORT,
    VETOR_AUSENTE,
    VETORES_FILE,
    ZONAS,
    ZONAS_FILE,
)

logger = logging.getLogger(__name__)

_ATRIBUTOS = [
    "codigo_alerta", "ano_deteccao", "data_deteccao", "data_imagem_anterior",
    "data_imagem_posterior", "data_publicacao", "vetor_pressao", "fontes_deteccao",
    "bioma", "estado", "municipio", "area_informada_ha",
]
_AREAS_GRUPO = [
    "quantidade_alertas", "quantidade_intersecoes", "area_somada_ha",
    "area_sem_sobreposicao_ha",
]


def conferir_silver(
    silver_dir: Path, ti_path: Path, codigo_ti: str, buffer_m: float, fontes: dict[Path, dict]
) -> dict:
    """Impede combinar a Silver com outro recorte, território ou publicação."""
    relatorio = json.loads((silver_dir / SILVER_REPORT).read_text(encoding="utf-8"))
    escopo = relatorio["escopo_espacial"]
    if (escopo["codigo_ti"], escopo["buffer_m"]) != (codigo_ti, buffer_m):
        raise QualityError("A Silver foi gerada para outro território ou entorno")
    atual = fingerprint(silver_dir / SILVER_FILE, use_hash=True)["sha256"]
    if atual != relatorio["sha256_silver"]:
        raise QualityError("Silver e relatório divergem; execute a etapa silver")
    territorio = fontes[ti_path]["sha256"]
    if territorio not in {f.get("sha256") for f in relatorio["fontes"]}:
        raise QualityError("A Silver territorial mudou; execute a etapa silver")
    return relatorio


def construir_zonas(territorio: gpd.GeoSeries, buffer_m: float) -> gpd.GeoDataFrame:
    """Interior e entorno externo, sem sobreposição, na projeção equivalente."""
    area = construir_area_estudo(territorio, buffer_m, CRS.from_user_input(CRS_FONTE))
    zonas = gpd.GeoSeries(
        [area.territorio, area.total.difference(area.territorio)], crs=CRS_FONTE
    ).to_crs(CRS_AREA)
    return gpd.GeoDataFrame(
        {"zona": list(ZONAS), "area_ha": shapely.area(zonas.to_numpy()) / M2_POR_HA},
        geometry=zonas.to_numpy(),
        crs=CRS_AREA,
    )


def _apenas_poligonos(geometria):
    """A interseção pode trazer linhas e pontos de contato junto com polígonos."""
    partes = shapely.get_parts(shapely.get_parts(np.array([geometria], dtype=object)))
    poligonos = [p for p in partes if p.geom_type == "Polygon" and not p.is_empty]
    return shapely.multipolygons(poligonos) if poligonos else shapely.MultiPolygon()


def intersectar(alertas: gpd.GeoDataFrame, zonas: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Uma linha por alerta e zona com área positiva; geometrias em CRS_AREA."""
    projetados = alertas.to_crs(CRS_AREA)
    area_alerta = shapely.area(projetados.geometry.to_numpy()) / M2_POR_HA
    partes = []
    for zona, geometria_zona in zip(zonas["zona"], zonas.geometry):
        recortes = np.array(
            [
                _apenas_poligonos(g)
                for g in shapely.intersection(projetados.geometry.to_numpy(), geometria_zona)
            ],
            dtype=object,
        )
        areas = shapely.area(recortes) if len(recortes) else np.array([], dtype=float)
        positivas = areas > AREA_MINIMA_M2
        parte = projetados.loc[positivas, _ATRIBUTOS].copy()
        parte.insert(0, "zona", zona)
        parte["area_alerta_ha"] = area_alerta[positivas]
        parte["area_intersectada_ha"] = areas[positivas] / M2_POR_HA
        parte["geometry"] = recortes[positivas]
        partes.append(parte)
    tabela = pd.concat(partes, ignore_index=True)
    tabela["vetor_pressao"] = tabela["vetor_pressao"].fillna(VETOR_AUSENTE)
    tabela["dias_ate_publicacao"] = (
        tabela["data_publicacao"] - tabela["data_deteccao"]
    ).dt.days.astype("Int64")
    return gpd.GeoDataFrame(tabela, geometry="geometry", crs=CRS_AREA).sort_values(
        ["zona", "codigo_alerta"], kind="stable"
    ).reset_index(drop=True)


def sobreposicao_entorno(ti_path: Path, codigo_ti: str, zonas, intersecoes) -> dict:
    """Parte do entorno e das interseções do entorno que cai em outras TIs."""
    entorno = zonas.set_index("zona").geometry[ENTORNO]
    resumo, uniao = sobreposicao_outras_tis(ti_path, codigo_ti, entorno, zonas.crs)
    do_entorno = intersecoes.loc[intersecoes["zona"] == ENTORNO].geometry.to_numpy()
    areas = shapely.area(shapely.intersection(do_entorno, uniao))
    dentro = areas > AREA_MINIMA_M2
    return {
        **resumo,
        "intersecoes": int(dentro.sum()),
        "area_intersecoes_ha": float(areas[dentro].sum()) / M2_POR_HA,
    }


def _areas(grupo: gpd.GeoDataFrame) -> dict:
    """Contagens e áreas de um conjunto de interseções de uma mesma zona."""
    uniao = shapely.union_all(grupo.geometry.to_numpy()) if len(grupo) else None
    return {
        "quantidade_alertas": int(grupo["codigo_alerta"].nunique()),
        "quantidade_intersecoes": len(grupo),
        "area_somada_ha": float(grupo["area_intersectada_ha"].sum()),
        "area_sem_sobreposicao_ha": 0.0 if uniao is None else float(uniao.area) / M2_POR_HA,
    }


def _proporcoes(linha: dict, area_zona_ha: float) -> dict:
    return {
        "percentual_area_com_alertas": linha["area_sem_sobreposicao_ha"] / area_zona_ha * 100,
        # 100 km² = 10.000 ha.
        "alertas_por_100_km2": linha["quantidade_alertas"] / area_zona_ha * 10_000,
    }


def _intervalo(grupo: pd.DataFrame) -> dict:
    dias = grupo["dias_ate_publicacao"].dropna().astype("float64")
    return {
        f"dias_publicacao_{nome}": float(getattr(dias, metodo)()) if len(dias) else np.nan
        for nome, metodo in (("media", "mean"), ("mediana", "median"), ("min", "min"), ("max", "max"))
    }


def tabela_indicadores(intersecoes, areas_zonas: dict[str, float]) -> pd.DataFrame:
    linhas = []
    for zona in ZONAS:
        grupo = intersecoes[intersecoes["zona"] == zona]
        linha = {"zona": zona, "area_zona_ha": areas_zonas[zona], **_areas(grupo)}
        areas = grupo["area_intersectada_ha"]
        linha |= {
            "diferenca_sobreposicao_ha": max(
                linha["area_somada_ha"] - linha["area_sem_sobreposicao_ha"], 0.0
            ),
            # Sem alertas, média, mediana e máximo são indefinidos, não zero.
            "area_media_ha": areas.mean(),
            "area_mediana_ha": areas.median(),
            "maior_intersecao_ha": areas.max(),
            **_proporcoes(linha, areas_zonas[zona]),
            **_intervalo(grupo),
        }
        linhas.append(linha)
    return pd.DataFrame(linhas)


def tabela_serie(intersecoes, areas_zonas, anos: range) -> pd.DataFrame:
    """Grade completa zona × ano; a união é feita dentro de cada ano."""
    linhas = []
    for zona in ZONAS:
        for ano in anos:
            grupo = intersecoes[
                (intersecoes["zona"] == zona) & (intersecoes["ano_deteccao"] == ano)
            ]
            linha = {"zona": zona, "ano": ano, **_areas(grupo)}
            linha |= _proporcoes(linha, areas_zonas[zona])
            linha["dias_publicacao_mediana"] = _intervalo(grupo)["dias_publicacao_mediana"]
            linhas.append(linha)
    return pd.DataFrame(linhas)


def tabela_vetores(intersecoes, areas_zonas) -> pd.DataFrame:
    """Zona × vetor, para os vetores observados em alguma das zonas."""
    linhas = []
    vetores = sorted(intersecoes["vetor_pressao"].unique())
    for zona in ZONAS:
        da_zona = intersecoes[intersecoes["zona"] == zona]
        total = da_zona["codigo_alerta"].nunique()
        for vetor in vetores:
            grupo = da_zona[da_zona["vetor_pressao"] == vetor]
            linha = {"zona": zona, "vetor_pressao": vetor, **_areas(grupo)}
            linha |= _proporcoes(linha, areas_zonas[zona])
            linha["percentual_alertas_zona"] = (
                linha["quantidade_alertas"] / total * 100 if total else np.nan
            )
            linhas.append(linha)
    colunas = [
        "zona", "vetor_pressao", *_AREAS_GRUPO,
        "percentual_area_com_alertas", "alertas_por_100_km2", "percentual_alertas_zona",
    ]
    tipos = {c: "float64" for c in colunas[2:]}
    tipos |= {"zona": "str", "vetor_pressao": "str",
              "quantidade_alertas": "int64", "quantidade_intersecoes": "int64"}
    return pd.DataFrame(linhas, columns=colunas).astype(tipos)


def validar(intersecoes, zonas, indicadores, serie) -> None:
    """Confere exclusividade das zonas, chaves e conservação de áreas e contagens."""
    sobreposicao = shapely.area(shapely.intersection(*zonas.geometry.to_numpy()))
    if sobreposicao > AREA_MINIMA_M2:
        raise QualityError("Zonas de interior e entorno sobrepostas")
    if intersecoes.duplicated(["zona", "codigo_alerta"]).any():
        raise QualityError("Chave zona-alerta duplicada")
    excesso = intersecoes.groupby("codigo_alerta")["area_intersectada_ha"].sum()
    totais = intersecoes.groupby("codigo_alerta")["area_alerta_ha"].first()
    if (excesso > totais * (1 + 1e-6) + 1e-4).any():
        raise QualityError("Interseções maiores que a área do próprio alerta")
    for linha in indicadores.itertuples():
        if linha.area_sem_sobreposicao_ha > linha.area_somada_ha + 1e-6:
            raise QualityError(f"União maior que a soma na zona {linha.zona}")
        if linha.area_sem_sobreposicao_ha > linha.area_zona_ha * (1 + 1e-9):
            raise QualityError(f"Alertas excedem a área da zona {linha.zona}")
        anual = serie[serie["zona"] == linha.zona]
        if anual["quantidade_intersecoes"].sum() != linha.quantidade_intersecoes:
            raise QualityError(f"Série anual não conserva as interseções ({linha.zona})")
        if not np.isclose(anual["area_somada_ha"].sum(), linha.area_somada_ha, rtol=1e-9):
            raise QualityError(f"Série anual não conserva a área ({linha.zona})")


def _identificar(tabela, contexto: dict):
    for posicao, (nome, valor) in enumerate(contexto.items()):
        tabela.insert(posicao, nome, valor)
    return tabela


def _gravar(tabela: pd.DataFrame, path: Path) -> None:
    tabela.to_parquet(path, compression="zstd", index=False)
    pd.testing.assert_frame_equal(tabela, pd.read_parquet(path))


def construir(
    *,
    silver_dir: Path,
    ti_path: Path,
    codigo_ti: str,
    ano_inicial: int,
    ano_final: int,
    buffer_m: float,
    fontes: dict[Path, dict],
    destino: Path,
) -> dict:
    """Grava os produtos Gold em `destino` e retorna o resumo da execução.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    silver = conferir_silver(silver_dir, ti_path, codigo_ti, buffer_m, fontes)
    alertas = read_geoparquet(silver_dir / SILVER_FILE)
    ti = carregar_territorio(ti_path, codigo_ti)
    nome_ti = str(ti["nome_ti"].iloc[0])

    periodo = alertas[alertas["ano_deteccao"].between(ano_inicial, ano_final)]
    logger.info("Gold | %d candidatos no período; calculando interseções", len(periodo))
    zonas = construir_zonas(ti.geometry, buffer_m)
    areas_zonas = dict(zip(zonas["zona"], zonas["area_ha"]))
    intersecoes = intersectar(periodo, zonas)

    anos = range(ano_inicial, ano_final + 1)
    indicadores = tabela_indicadores(intersecoes, areas_zonas)
    serie = tabela_serie(intersecoes, areas_zonas, anos)
    vetores = tabela_vetores(intersecoes, areas_zonas)
    validar(intersecoes, zonas, indicadores, serie)
    sobreposicao = sobreposicao_entorno(ti_path, codigo_ti, zonas, intersecoes)

    ids = {zona: set(intersecoes.loc[intersecoes["zona"] == zona, "codigo_alerta"])
           for zona in ZONAS}
    contexto = {
        "codigo_ti": codigo_ti, "nome_ti": nome_ti,
        "ano_inicial": ano_inicial, "ano_final": ano_final, "buffer_m": buffer_m,
    }
    # Áreas já calculadas em CRS_AREA; as geometrias voltam ao CRS da fonte.
    write_geoparquet(
        _identificar(intersecoes.to_crs(CRS_FONTE), contexto), destino / INTERSECOES_FILE
    )
    write_geoparquet(_identificar(zonas.to_crs(CRS_FONTE), contexto), destino / ZONAS_FILE)
    indicadores = _identificar(indicadores, contexto)
    _gravar(indicadores, destino / INDICADORES_FILE)
    _gravar(_identificar(serie, contexto), destino / SERIE_FILE)
    _gravar(_identificar(vetores, contexto), destino / VETORES_FILE)

    resumo = indicadores.set_index("zona")
    colunas = [c for c in resumo.columns if c not in contexto]
    return {
        **contexto,
        "colecao": FONTE,
        "versao_fonte": silver["versao_fonte"],
        "data_publicacao_maxima_candidatos": silver["data_publicacao_maxima_candidatos"],
        "crs_area": CRS_AREA,
        "feicoes_nacionais": silver["feicoes_nacionais"],
        "candidatos_espaciais": len(alertas),
        "candidatos_no_periodo": len(periodo),
        "alertas_distintos": len(ids[INTERIOR] | ids[ENTORNO]),
        "intersecoes": len(intersecoes),
        "alertas_nas_duas_zonas": len(ids[INTERIOR] & ids[ENTORNO]),
        "sobreposicao_entorno": sobreposicao,
        "indicadores": {
            zona: {
                c: None if pd.isna(resumo.at[zona, c]) else resumo.at[zona, c].item()
                for c in colunas
            }
            for zona in ZONAS
        },
        "status": "CONCLUIDO",
    }
