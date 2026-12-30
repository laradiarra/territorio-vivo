"""Orquestra a PoC 005: Raw → Silver → Gold, ou uma etapa isolada."""

from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from territorio_vivo.config import (
    ALERTAS_GOLD_DIR as GOLD_DIR,
    ALERTAS_RAW_PATH as FONTE_PATH,
    ALERTAS_SILVER_DIR as SILVER_DIR,
    TI_SILVER_PATH,
)
from territorio_vivo.processing.zonas import nome_analise
from territorio_vivo.storage.execucao import execucao_atomica

from . import gold, silver
from .contrato import (
    ANO_FINAL,
    ANO_INICIAL,
    ANO_MINIMO_FONTE,
    CODIGO_TI,
    DISTANCIA_KM,
    GOLD_FILES,
    GOLD_REPORT,
    SILVER_FILES,
)

logger = logging.getLogger(__name__)

_OBRIGATORIOS = (".shx", ".dbf", ".prj")
_OPCIONAIS = (".cpg", ".qix", ".sbn", ".sbx")


def componentes(fonte: Path) -> list[Path]:
    """Arquivos do Shapefile que influenciam a leitura."""
    return [
        fonte,
        *(fonte.with_suffix(s) for s in _OBRIGATORIOS),
        *(p for s in _OPCIONAIS if (p := fonte.with_suffix(s)).is_file()),
    ]


def _validar_parametros(etapa, codigo_ti, ano_inicial, ano_final, distancia_km) -> None:
    if etapa not in {"silver", "gold", "completo"}:
        raise ValueError(f"Etapa inválida: {etapa}")
    # O código compõe o nome da pasta de saída.
    if not re.fullmatch(r"[0-9]+", codigo_ti):
        raise ValueError(f"Código territorial deve conter apenas dígitos: {codigo_ti!r}")
    if ano_inicial > ano_final:
        raise ValueError("O ano inicial não pode ser posterior ao ano final")
    if ano_inicial < ANO_MINIMO_FONTE:
        raise ValueError(
            f"A fonte não tem detecções anteriores a {ANO_MINIMO_FONTE}; "
            "anos sem cobertura não podem ser apresentados como zero"
        )
    if not math.isfinite(distancia_km) or distancia_km <= 0:
        raise ValueError("A distância do entorno deve ser positiva, em quilômetros")


def _validar_cobertura(versao: str | None, ano_final: int) -> None:
    if versao and ano_final > int(versao[:4]):
        raise ValueError(f"Ano final {ano_final} posterior à exportação da fonte ({versao})")


def run_pipeline(
    etapa: str = "completo",
    *,
    codigo_ti: str = CODIGO_TI,
    ano_inicial: int = ANO_INICIAL,
    ano_final: int = ANO_FINAL,
    distancia_km: float = DISTANCIA_KM,
    fonte_path: str | Path = FONTE_PATH,
    ti_path: str | Path = TI_SILVER_PATH,
    silver_dir: str | Path = SILVER_DIR,
    gold_dir: str | Path = GOLD_DIR,
) -> dict:
    """Prepara todas as saídas em temporários e só publica após validá-las.

    A substituição é atômica por arquivo; o relatório Gold é o último.
    """
    codigo_ti = str(codigo_ti)
    _validar_parametros(etapa, codigo_ti, ano_inicial, ano_final, distancia_km)
    buffer_m = float(distancia_km) * 1000
    fonte_path, ti_path = Path(fonte_path), Path(ti_path)
    analise = nome_analise(codigo_ti, ano_inicial, ano_final, buffer_m)
    silver_dir = Path(silver_dir) / analise
    gold_dir = Path(gold_dir) / analise
    fazer_silver = etapa in {"silver", "completo"}
    fazer_gold = etapa in {"gold", "completo"}

    entradas = [ti_path]
    saidas = []
    if fazer_silver:
        _validar_cobertura(silver.versao_fonte(fonte_path), ano_final)
        entradas += componentes(fonte_path)
        saidas += [silver_dir / n for n in SILVER_FILES]
    else:
        # A Gold isolada não relê a base nacional.
        entradas += [silver_dir / n for n in SILVER_FILES]
    if fazer_gold:
        saidas += [gold_dir / n for n in (*GOLD_FILES, GOLD_REPORT)]

    inicio = perf_counter()
    execucao = {
        "run_id": uuid4().hex,
        "executado_em": datetime.now(timezone.utc).isoformat(),
        "parametros": {
            "codigo_ti": codigo_ti,
            "ano_inicial": ano_inicial,
            "ano_final": ano_final,
            "distancia_km": distancia_km,
        },
    }
    logger.info("Iniciando PoC 005 | %s | etapa %s", analise, etapa)

    with execucao_atomica(entradas, saidas, prefixo="alertas") as lote:
        relatorio = {**execucao, "etapa": etapa, "fontes": list(lote.fontes.values())}
        relatorio["hash_segundos"] = round(perf_counter() - inicio, 3)
        silver_para_gold = silver_dir

        if fazer_silver:
            marco = perf_counter()
            silver_para_gold = lote.temporario(silver_dir)
            relatorio["silver"] = silver.construir(
                fonte_path=fonte_path,
                ti_path=ti_path,
                codigo_ti=codigo_ti,
                buffer_m=buffer_m,
                fontes=lote.fontes,
                execucao=execucao,
                destino=silver_para_gold,
            )
            relatorio["silver_segundos"] = round(perf_counter() - marco, 3)
            lote.preparar(silver_para_gold, silver_dir, SILVER_FILES)
            logger.info("Camada Silver preparada em %.2f s", relatorio["silver_segundos"])

        if fazer_gold:
            marco = perf_counter()
            pasta = lote.temporario(gold_dir)
            relatorio["gold"] = gold.construir(
                silver_dir=silver_para_gold,
                ti_path=ti_path,
                codigo_ti=codigo_ti,
                ano_inicial=ano_inicial,
                ano_final=ano_final,
                buffer_m=buffer_m,
                fontes=lote.fontes,
                destino=pasta,
            )
            _validar_cobertura(relatorio["gold"]["versao_fonte"], ano_final)
            relatorio["gold_segundos"] = round(perf_counter() - marco, 3)
            lote.preparar(pasta, gold_dir, GOLD_FILES)
            lote.relatorio_final(pasta, gold_dir, GOLD_REPORT, {
                **execucao,
                **relatorio["gold"],
                "segundos": relatorio["gold_segundos"],
                "fontes": relatorio["fontes"],
            })
            logger.info("Camada Gold preparada em %.2f s", relatorio["gold_segundos"])

        relatorio["saidas"] = [str(destino) for destino in lote.publicar()]

    relatorio["segundos_total"] = round(perf_counter() - inicio, 3)
    relatorio["status"] = "CONCLUIDO"
    logger.info("Pipeline concluído em %.2f s", relatorio["segundos_total"])
    return relatorio
