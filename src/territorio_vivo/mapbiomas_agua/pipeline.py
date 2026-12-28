"""Orquestra a PoC 003: Raw → Silver → Gold, ou uma etapa isolada."""

from __future__ import annotations

import logging
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from territorio_vivo.config import (
    AGUA_GOLD_DIR as GOLD_DIR,
    HIDROGRAFIA_GOLD_DIR,
    MAPBIOMAS_AGUA_RAW_PATH as RAW_PATH,
    MAPBIOMAS_AGUA_SILVER_PATH as SILVER_PATH,
)
from territorio_vivo.storage.lineage import assert_unchanged, fingerprint, write_json
from territorio_vivo.storage.publish import check_paths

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
    check_paths(entradas, saidas)

    inicio = perf_counter()
    run_id = uuid4().hex
    executado_em = datetime.now(timezone.utc).isoformat()
    fontes = {p: fingerprint(p, use_hash=True) for p in entradas}
    relatorio = {
        "run_id": run_id,
        "etapa": etapa,
        "executado_em": executado_em,
        "fontes": list(fontes.values()),
    }
    logger.info("Iniciando PoC 003 | Etapa: %s | run_id: %s", etapa, run_id)

    with ExitStack() as pilha:
        publicar = []
        silver_para_gold = silver_path

        def temporario(pasta: Path) -> Path:
            pasta.mkdir(parents=True, exist_ok=True)
            return Path(pilha.enter_context(TemporaryDirectory(prefix=".agua-", dir=pasta)))

        if fazer_silver:
            pasta = temporario(silver_path.parent)
            silver_para_gold = pasta / silver_path.name
            qualidade = silver.construir(raw_path, silver_para_gold)
            qualidade.update(run_id=run_id, executado_em=executado_em, fontes=[fontes[raw_path]])
            write_json(pasta / SILVER_REPORT, qualidade)
            relatorio["silver"] = qualidade
            publicar += [
                (silver_para_gold, silver_path),
                (pasta / SILVER_REPORT, silver_path.with_name(SILVER_REPORT)),
            ]
            logger.info("Camada Silver preparada")

        if fazer_gold:
            pasta = temporario(gold_dir)
            contagens = gold.construir(silver_para_gold, hidrografia_path, pasta)
            publicar += [(pasta / n, gold_dir / n) for n in (SERIE_FILE, INDICADORES_FILE)]
            relatorio.update(contagens)
            write_json(pasta / GOLD_REPORT, {
                **contagens,
                "run_id": run_id,
                "executado_em": executado_em,
                "fontes": relatorio["fontes"],
            })
            publicar.append((pasta / GOLD_REPORT, gold_dir / GOLD_REPORT))
            logger.info("Camada Gold preparada")

        for caminho, snapshot in fontes.items():
            assert_unchanged(caminho, snapshot)
        check_paths(entradas, saidas)
        for origem, destino in publicar:
            origem.replace(destino)

    relatorio["segundos_total"] = round(perf_counter() - inicio, 3)
    relatorio["status"] = "CONCLUIDO"
    logger.info("Pipeline concluído em %.2f s", relatorio["segundos_total"])
    return relatorio
