"""Orquestra a PoC 003: Raw → Silver → Gold, ou uma etapa isolada."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from territorio_vivo.config import (
    AGUA_GOLD_DIR as GOLD_DIR,
    HIDROGRAFIA_GOLD_DIR,
    MAPBIOMAS_AGUA_RAW_PATH as RAW_PATH,
    MAPBIOMAS_AGUA_SILVER_PATH as SILVER_PATH,
)
from territorio_vivo.storage.execucao import execucao_atomica
from territorio_vivo.storage.lineage import write_json

from . import gold, silver
from .contrato import GOLD_REPORT, INDICADORES_FILE, SERIE_FILE, SILVER_REPORT

logger = logging.getLogger(__name__)

HIDROGRAFIA_PATH = HIDROGRAFIA_GOLD_DIR / "indicadores_hidrograficos.parquet"


def run_pipeline(
    etapa: str = "completo",
    *,
    raw_path: str | Path = RAW_PATH,
    silver_path: str | Path = SILVER_PATH,
    hidrografia_path: str | Path = HIDROGRAFIA_PATH,
    gold_dir: str | Path = GOLD_DIR,
) -> dict:
    """Prepara todas as saídas em temporários e só publica após validá-las.

    A substituição é atômica por arquivo; o relatório Gold é o último.
    """
    if etapa not in {"silver", "gold", "completo"}:
        raise ValueError(f"Etapa inválida: {etapa}")
    raw_path, silver_path, hidrografia_path, gold_dir = map(
        Path, (raw_path, silver_path, hidrografia_path, gold_dir)
    )
    fazer_silver = etapa in {"silver", "completo"}
    fazer_gold = etapa in {"gold", "completo"}

    entradas = [raw_path] if fazer_silver else [silver_path]
    saidas = [silver_path, silver_path.with_name(SILVER_REPORT)] if fazer_silver else []
    if fazer_gold:
        entradas.append(hidrografia_path)
        saidas += [gold_dir / n for n in (SERIE_FILE, INDICADORES_FILE, GOLD_REPORT)]

    inicio = perf_counter()
    run_id = uuid4().hex
    executado_em = datetime.now(timezone.utc).isoformat()
    logger.info("Iniciando PoC 003 | Etapa: %s | run_id: %s", etapa, run_id)

    with execucao_atomica(entradas, saidas, prefixo="agua") as lote:
        relatorio = {
            "run_id": run_id,
            "etapa": etapa,
            "executado_em": executado_em,
            "fontes": list(lote.fontes.values()),
        }
        silver_para_gold = silver_path

        if fazer_silver:
            pasta = lote.temporario(silver_path.parent)
            silver_para_gold = pasta / silver_path.name
            qualidade = silver.construir(raw_path, silver_para_gold)
            qualidade.update(run_id=run_id, executado_em=executado_em, fontes=[lote.fontes[raw_path]])
            write_json(pasta / SILVER_REPORT, qualidade)
            relatorio["silver"] = qualidade
            lote.preparar(pasta, silver_path.parent, (silver_path.name, SILVER_REPORT))
            logger.info("Camada Silver preparada")

        if fazer_gold:
            pasta = lote.temporario(gold_dir)
            contagens = gold.construir(silver_para_gold, hidrografia_path, pasta)
            lote.preparar(pasta, gold_dir, (SERIE_FILE, INDICADORES_FILE))
            relatorio.update(contagens)
            lote.relatorio_final(pasta, gold_dir, GOLD_REPORT, {
                **contagens,
                "run_id": run_id,
                "executado_em": executado_em,
                "fontes": relatorio["fontes"],
            })
            logger.info("Camada Gold preparada")

        lote.publicar()

    relatorio["segundos_total"] = round(perf_counter() - inicio, 3)
    relatorio["status"] = "CONCLUIDO"
    logger.info("Pipeline concluído em %.2f s", relatorio["segundos_total"])
    return relatorio
