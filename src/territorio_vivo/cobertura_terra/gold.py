"""Gold da PoC 004: cobertura, variações, transições, indicadores e mapa."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from territorio_vivo.processing.zonas import carregar_territorio, sobreposicao_outras_tis
from territorio_vivo.quality.errors import QualityError

from . import raster
from .contrato import (
    AUSENTE,
    COBERTURA_FILE,
    COLECAO,
    DIM_CLASSES_FILE,
    INDICADORES_FILE,
    M2_POR_HA,
    MANIFESTO_FILE,
    MAPA_FILE,
    OBSERVADA,
    SEM_DADOS,
    TRANSICOES_FILE,
    VARIACAO_FILE,
    ZONAS,
)
from .silver import qualidade_area

logger = logging.getLogger(__name__)


def conferir_manifesto(
    silver_dir: Path, rasters: dict[int, Path], fontes: dict[Path, dict]
) -> None:
    """Impede combinar a Silver com rasters diferentes dos que ela validou."""
    manifesto = json.loads((silver_dir / MANIFESTO_FILE).read_text(encoding="utf-8"))
    registrados = {item["ano"]: item["sha256"] for item in manifesto["rasters"]}
    atuais = {ano: fontes[path]["sha256"] for ano, path in rasters.items()}
    if registrados != atuais:
        raise QualityError(
            "Os rasters diferem dos registrados no manifesto Silver; execute a etapa silver."
        )


def tabela_cobertura(
    valores: dict[int, np.ndarray],
    validos: dict[int, np.ndarray],
    mascaras: dict[str, np.ndarray],
    areas_linha: np.ndarray,
) -> pd.DataFrame:
    """Grade completa zona × ano × classe, com os pixels válidos de cada ano."""
    zonal = {
        (zona, ano): raster.estatistica_zonal(
            valores[ano], mascaras[zona] & validos[ano], areas_linha
        )
        for zona in ZONAS
        for ano in valores
    }
    classes = sorted({c for estatistica in zonal.values() for c in estatistica})
    linhas = []
    for (zona, ano), estatistica in zonal.items():
        total = sum(area for _, area in estatistica.values())
        for classe in classes:
            pixels, area = estatistica.get(classe, (0, 0.0))
            if not estatistica:
                situacao, area, percentual = SEM_DADOS, None, None
            else:
                situacao = OBSERVADA if pixels else AUSENTE
                percentual = area / total * 100
            linhas.append({
                "zona": zona, "ano": ano, "classe_id": classe,
                "quantidade_pixels": pixels, "area_ha": area,
                "percentual_zona_mapeada": percentual,
                "status_observacao": situacao,
            })
    return pd.DataFrame(linhas).astype(
        {"area_ha": "float64", "percentual_zona_mapeada": "float64"}
    )


def tabela_transicoes(
    origem: np.ndarray,
    destino: np.ndarray,
    comuns: np.ndarray,
    mascaras: dict[str, np.ndarray],
    areas_linha: np.ndarray,
) -> pd.DataFrame:
    linhas = [
        {
            "zona": zona, "classe_origem": de, "classe_destino": para,
            "quantidade_pixels": pixels, "area_ha": area, "classe_mantida": de == para,
        }
        for zona in ZONAS
        for de, para, pixels, area in raster.transicoes(
            origem, destino, mascaras[zona] & comuns, areas_linha
        )
    ]
    return pd.DataFrame(linhas, columns=[
        "zona", "classe_origem", "classe_destino",
        "quantidade_pixels", "area_ha", "classe_mantida",
    ])


def tabela_variacao(transicoes: pd.DataFrame, classes: list[int]) -> pd.DataFrame:
    """Compara as classes sobre os pixels válidos nos dois anos (mesma superfície)."""
    indice = pd.MultiIndex.from_product([ZONAS, classes], names=["zona", "classe_id"])
    tabela = pd.DataFrame(index=indice)
    for coluna, chave in (
        ("area_inicial_ha", "classe_origem"),
        ("area_final_ha", "classe_destino"),
    ):
        soma = transicoes.groupby(["zona", chave])["area_ha"].sum()
        soma.index.names = ["zona", "classe_id"]
        tabela[coluna] = soma.reindex(indice, fill_value=0.0)

    # Zona sem pixel comparável: ausência de dados, não área zero.
    observadas = tabela.index.get_level_values("zona").isin(transicoes["zona"])
    tabela.loc[~observadas, ["area_inicial_ha", "area_final_ha"]] = np.nan
    tabela["variacao_ha"] = tabela["area_final_ha"] - tabela["area_inicial_ha"]
    # Base zero: a variação percentual é indefinida, não zero nem infinita.
    base = tabela["area_inicial_ha"].where(tabela["area_inicial_ha"] > 0)
    tabela["variacao_pct"] = tabela["variacao_ha"] / base * 100
    tabela["status_observacao"] = np.select(
        [~observadas, (tabela["area_inicial_ha"] + tabela["area_final_ha"]) > 0],
        [SEM_DADOS, OBSERVADA],
        default=AUSENTE,
    )
    return tabela.reset_index()


def tabela_indicadores(
    transicoes: pd.DataFrame,
    comuns: np.ndarray,
    mascaras: dict[str, np.ndarray],
    areas_linha: np.ndarray,
) -> pd.DataFrame:
    pesos = np.broadcast_to(areas_linha[:, None], comuns.shape)
    linhas = []
    for zona in ZONAS:
        da_zona = transicoes[transicoes["zona"] == zona]
        analisada = float(da_zona["area_ha"].sum()) if len(da_zona) else None
        alterada = (
            float(da_zona.loc[~da_zona["classe_mantida"], "area_ha"].sum())
            if len(da_zona) else None
        )
        total = float(pesos[mascaras[zona]].sum()) / M2_POR_HA
        linhas.append({
            "zona": zona,
            "area_rasterizada_ha": total,
            "area_analisada_ha": analisada,
            "area_sem_dados_ha": float(pesos[mascaras[zona] & ~comuns].sum()) / M2_POR_HA,
            "area_alterada_ha": alterada,
            "area_classe_mantida_ha": None if analisada is None else analisada - alterada,
            "percentual_area_alterada": None if not analisada else alterada / analisada * 100,
            "quantidade_pixels_analisados": int((mascaras[zona] & comuns).sum()),
        })
    numericas = [
        "area_analisada_ha", "area_alterada_ha",
        "area_classe_mantida_ha", "percentual_area_alterada",
    ]
    return pd.DataFrame(linhas).astype({c: "float64" for c in numericas})


def validar(
    cobertura: pd.DataFrame,
    transicoes: pd.DataFrame,
    indicadores: pd.DataFrame,
    mascaras: dict[str, np.ndarray],
) -> None:
    """Confere exclusividade das zonas e conservação de pixels e áreas."""
    if (mascaras[ZONAS[0]] & mascaras[ZONAS[1]]).any():
        raise QualityError("Máscaras de interior e entorno sobrepostas")
    for linha in indicadores.itertuples():
        pixels = transicoes.loc[transicoes["zona"] == linha.zona, "quantidade_pixels"].sum()
        if pixels != linha.quantidade_pixels_analisados:
            raise QualityError(f"Matriz de transição não conserva os pixels ({linha.zona})")
        analisada = 0.0 if np.isnan(linha.area_analisada_ha) else linha.area_analisada_ha
        if not np.isclose(
            analisada + linha.area_sem_dados_ha, linha.area_rasterizada_ha,
            rtol=1e-9, atol=1e-6,
        ):
            raise QualityError(f"Áreas não conservadas na zona {linha.zona}")
    if cobertura.duplicated(["zona", "ano", "classe_id"]).any():
        raise QualityError("Chave zona-ano-classe duplicada")


def _enriquecer(tabela: pd.DataFrame, nomes: pd.Series, contexto: dict) -> pd.DataFrame:
    """Acrescenta a identificação da análise e os nomes das classes."""
    for coluna, nome in (
        ("classe_id", "nome_classe"),
        ("classe_origem", "nome_origem"),
        ("classe_destino", "nome_destino"),
    ):
        if coluna in tabela:
            tabela[nome] = tabela[coluna].map(nomes).astype("string")
            tabela[coluna] = tabela[coluna].astype("int16")
    for posicao, (nome, valor) in enumerate(contexto.items()):
        tabela.insert(posicao, nome, valor)
    return tabela


def construir(
    *,
    silver_dir: Path,
    rasters: dict[int, Path],
    ti_path: Path,
    codigo_ti: str,
    buffer_m: float,
    tolerancia_sem_dados_pct: float,
    fontes: dict[Path, dict],
    destino: Path,
) -> dict:
    """Grava os produtos Gold em `destino` e retorna o resumo da execução.

    Não publica: o pipeline decide quando substituir a camada vigente.
    """
    conferir_manifesto(silver_dir, rasters, fontes)
    dim = pd.read_parquet(silver_dir / DIM_CLASSES_FILE)
    nomes = dim.set_index("classe_id")["nome_classe"]

    inicial, final = sorted(rasters)
    grade = raster.ler_grade(rasters[inicial])
    raster.validar_grade(grade, str(inicial))
    grade_final = raster.ler_grade(rasters[final])
    raster.validar_grade(grade_final, str(final))
    raster.exigir_compatibilidade(grade, grade_final)

    ti = carregar_territorio(ti_path, codigo_ti)
    area = raster.construir_area_estudo(ti.geometry, buffer_m, grade.crs)
    raster.exigir_cobertura(grade, area)
    mascaras = raster.mascaras_zonais(area, grade)
    for path in rasters.values():
        qualidade_area(path, mascaras, tolerancia_sem_dados_pct)

    valores, validos = {}, {}
    for ano, path in sorted(rasters.items()):
        valores[ano], validos[ano] = raster.ler_banda(path)
        em_estudo = validos[ano] & (mascaras[ZONAS[0]] | mascaras[ZONAS[1]])
        desconhecidas = sorted(set(np.unique(valores[ano][em_estudo]).tolist()) - set(nomes.index))
        if desconhecidas:
            raise QualityError(f"Classes ausentes da dimensão em {ano}: {desconhecidas}")

    areas_linha = raster.area_por_linha_m2(grade)
    comuns = validos[inicial] & validos[final]

    logger.info("Gold | estatística zonal e transições")
    cobertura = tabela_cobertura(valores, validos, mascaras, areas_linha)
    transicoes = tabela_transicoes(
        valores[inicial], valores[final], comuns, mascaras, areas_linha
    )
    classes = sorted(cobertura["classe_id"].unique().tolist())
    variacao = tabela_variacao(transicoes, classes)
    indicadores = tabela_indicadores(transicoes, comuns, mascaras, areas_linha)
    validar(cobertura, transicoes, indicadores, mascaras)

    contexto = {"codigo_ti": codigo_ti, "nome_ti": str(ti["nome_ti"].iloc[0])}
    periodo = {**contexto, "ano_inicial": inicial, "ano_final": final}
    indicadores["buffer_m"] = buffer_m
    indicadores["crs_metrico"] = area.crs_metrico
    tabelas = {
        COBERTURA_FILE: _enriquecer(cobertura, nomes, contexto),
        VARIACAO_FILE: _enriquecer(variacao, nomes, periodo),
        TRANSICOES_FILE: _enriquecer(transicoes, nomes, periodo),
        INDICADORES_FILE: _enriquecer(indicadores, nomes, periodo),
    }
    for nome, tabela in tabelas.items():
        tabela.to_parquet(destino / nome, compression="zstd", index=False)
        pd.testing.assert_frame_equal(tabela, pd.read_parquet(destino / nome))

    logger.info("Gold | gravando mapa de mudanças")
    selecao = (mascaras[ZONAS[0]] | mascaras[ZONAS[1]]) & comuns
    raster.gravar_mapa(
        destino / MAPA_FILE,
        raster.mapa_mudancas(valores[inicial], valores[final], selecao),
        grade,
        {
            "codigo_ti": codigo_ti,
            "ano_inicial": str(inicial),
            "ano_final": str(final),
            "buffer_m": str(buffer_m),
        },
    )

    # Medida geométrica sobre os limites, independente da grade do raster.
    sobreposicao, _ = sobreposicao_outras_tis(
        ti_path, codigo_ti, area.total.difference(area.territorio), grade.crs
    )

    resumo = indicadores.set_index("zona")
    legenda = dim.set_index("classe_id")
    return {
        **periodo,
        "colecao": COLECAO,
        # Legenda das classes presentes, para os consumidores não lerem a Silver.
        "classes": [
            {
                "classe_id": int(c),
                "nome_classe": str(legenda.at[c, "nome_classe"]),
                "cor": str(legenda.at[c, "cor"]),
            }
            for c in classes
        ],
        "buffer_m": buffer_m,
        "crs_metrico": area.crs_metrico,
        "sobreposicao_entorno": sobreposicao,
        "indicadores": {
            zona: {
                coluna: None if pd.isna(resumo.at[zona, coluna]) else float(resumo.at[zona, coluna])
                for coluna in (
                    "area_analisada_ha", "area_alterada_ha", "area_classe_mantida_ha",
                    "percentual_area_alterada", "area_sem_dados_ha",
                )
            }
            for zona in ZONAS
        },
        "status": "CONCLUIDO",
    }
