"""Orquestra a PoC 004: Raw → Silver → Gold, ou uma etapa isolada."""

from __future__ import annotations

import logging
import math
import re
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from territorio_vivo.config import (
    COBERTURA_GOLD_DIR as GOLD_DIR,
    COBERTURA_SILVER_DIR as SILVER_DIR,
    MAPBIOMAS_COBERTURA_DIR,
    MAPBIOMAS_COBERTURA_RASTER,
    MAPBIOMAS_LEGENDA_PATH as LEGENDA_PATH,
    TI_SILVER_PATH,
)
from territorio_vivo.storage.lineage import assert_unchanged, fingerprint, write_json
from territorio_vivo.storage.publish import check_paths

from . import gold, silver
from .contrato import (
    ANO_FINAL,
    ANO_INICIAL,
    BUFFER_M,
    CODIGO_TI,
    DIM_CLASSES_FILE,
    GOLD_FILES,
    GOLD_REPORT,
    MANIFESTO_FILE,
    SILVER_FILES,
    TOLERANCIA_SEM_DADOS_PCT,
)

logger = logging.getLogger(__name__)


def nome_analise(codigo_ti: str, ano_inicial: int, ano_final: int, buffer_m: float) -> str:
    """Pasta da análise: parâmetros diferentes não sobrescrevem uns aos outros."""
    distancia = f"{buffer_m:f}".rstrip("0").rstrip(".")
    return f"ti_{codigo_ti}_{ano_inicial}_{ano_final}_buffer_{distancia}m"


def _validar_parametros(etapa, codigo_ti, ano_inicial, ano_final, buffer_m, tolerancia) -> None:
    if etapa not in {"silver", "gold", "completo"}:
        raise ValueError(f"Etapa inválida: {etapa}")
    # O código compõe o nome da pasta de saída.
    if not re.fullmatch(r"[0-9]+", codigo_ti):
        raise ValueError(f"Código territorial deve conter apenas dígitos: {codigo_ti!r}")
    if ano_inicial >= ano_final:
        raise ValueError("O ano inicial deve ser anterior ao ano final")
    if not math.isfinite(buffer_m) or buffer_m <= 0:
        raise ValueError("A distância do buffer deve ser positiva, em metros")
    if not 0 <= tolerancia <= 100:
        raise ValueError("A tolerância de NoData deve estar entre 0 e 100%")


def run_pipeline(
    etapa: str = "completo",
    *,
    codigo_ti: str = CODIGO_TI,
    ano_inicial: int = ANO_INICIAL,
    ano_final: int = ANO_FINAL,
    buffer_m: float = BUFFER_M,
    raster_inicial: str | Path | None = None,
    raster_final: str | Path | None = None,
    legenda_path: str | Path = LEGENDA_PATH,
    ti_path: str | Path = TI_SILVER_PATH,
    silver_dir: str | Path = SILVER_DIR,
    gold_dir: str | Path = GOLD_DIR,
    tolerancia_sem_dados_pct: float = TOLERANCIA_SEM_DADOS_PCT,
) -> dict:
    """Prepara todas as saídas em temporários e só publica após validá-las.

    A substituição é atômica por arquivo; o relatório Gold é o último.
    """
    codigo_ti = str(codigo_ti)
    _validar_parametros(
        etapa, codigo_ti, ano_inicial, ano_final, buffer_m, tolerancia_sem_dados_pct
    )
    rasters = {
        ano: Path(caminho) if caminho is not None
        else MAPBIOMAS_COBERTURA_DIR / MAPBIOMAS_COBERTURA_RASTER.format(ano=ano)
        for ano, caminho in ((ano_inicial, raster_inicial), (ano_final, raster_final))
    }
    legenda_path, ti_path = Path(legenda_path), Path(ti_path)
    analise = nome_analise(codigo_ti, ano_inicial, ano_final, buffer_m)
    silver_dir = Path(silver_dir) / analise
    gold_dir = Path(gold_dir) / analise
    fazer_silver = etapa in {"silver", "completo"}
    fazer_gold = etapa in {"gold", "completo"}

    entradas = [*rasters.values(), ti_path]
    saidas = []
    if fazer_silver:
        entradas.append(legenda_path)
        saidas += [silver_dir / n for n in SILVER_FILES]
    else:
        entradas += [silver_dir / DIM_CLASSES_FILE, silver_dir / MANIFESTO_FILE]
    if fazer_gold:
        saidas += [gold_dir / n for n in (*GOLD_FILES, GOLD_REPORT)]
    check_paths(entradas, saidas)

    inicio = perf_counter()
    execucao = {
        "run_id": uuid4().hex,
        "executado_em": datetime.now(timezone.utc).isoformat(),
        "parametros": {
            "codigo_ti": codigo_ti,
            "ano_inicial": ano_inicial,
            "ano_final": ano_final,
            "buffer_m": buffer_m,
            "tolerancia_sem_dados_pct": tolerancia_sem_dados_pct,
        },
    }
    fontes = {p: fingerprint(p, use_hash=True) for p in entradas}
    relatorio = {**execucao, "etapa": etapa, "fontes": list(fontes.values())}
    comuns = {
        "rasters": rasters,
        "ti_path": ti_path,
        "codigo_ti": codigo_ti,
        "buffer_m": buffer_m,
        "tolerancia_sem_dados_pct": tolerancia_sem_dados_pct,
        "fontes": fontes,
    }
    logger.info("Iniciando PoC 004 | %s | etapa %s", analise, etapa)

    with ExitStack() as pilha:
        publicar = []
        silver_para_gold = silver_dir

        def temporario(pasta: Path) -> Path:
            pasta.mkdir(parents=True, exist_ok=True)
            return Path(pilha.enter_context(TemporaryDirectory(prefix=".cobertura-", dir=pasta)))

        if fazer_silver:
            marco = perf_counter()
            silver_para_gold = temporario(silver_dir)
            relatorio["silver"] = silver.construir(
                **comuns, legenda_path=legenda_path, execucao=execucao, destino=silver_para_gold
            )
            relatorio["silver_segundos"] = round(perf_counter() - marco, 3)
            publicar += [(silver_para_gold / n, silver_dir / n) for n in SILVER_FILES]
            logger.info("Camada Silver preparada em %.2f s", relatorio["silver_segundos"])

        if fazer_gold:
            marco = perf_counter()
            pasta = temporario(gold_dir)
            relatorio["gold"] = gold.construir(
                **comuns, silver_dir=silver_para_gold, destino=pasta
            )
            relatorio["gold_segundos"] = round(perf_counter() - marco, 3)
            publicar += [(pasta / n, gold_dir / n) for n in GOLD_FILES]
            write_json(pasta / GOLD_REPORT, {
                **execucao,
                **relatorio["gold"],
                "segundos": relatorio["gold_segundos"],
                "fontes": relatorio["fontes"],
            })
            publicar.append((pasta / GOLD_REPORT, gold_dir / GOLD_REPORT))
            logger.info("Camada Gold preparada em %.2f s", relatorio["gold_segundos"])

        for caminho, snapshot in fontes.items():
            assert_unchanged(caminho, snapshot)
        check_paths(entradas, saidas)
        for origem, destino in publicar:
            origem.replace(destino)

    relatorio["saidas"] = [str(destino) for _, destino in publicar]
    relatorio["segundos_total"] = round(perf_counter() - inicio, 3)
    relatorio["status"] = "CONCLUIDO"
    logger.info("Pipeline concluído em %.2f s", relatorio["segundos_total"])
    return relatorio
