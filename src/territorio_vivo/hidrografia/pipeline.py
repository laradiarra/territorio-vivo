"""Orquestra a segunda PoC sem alterar o pipeline de terras indígenas."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from territorio_vivo.config import BASE_DIR, TI_SILVER_PATH

from .gold import build_gold
from .io import check_paths
from .silver import build_silver

logger = logging.getLogger(__name__)

RAW_PATH = BASE_DIR / "data/raw/ana/bho6/geoft_bho_trecho_drenagem.gpkg"
SILVER_PATH = BASE_DIR / "data/silver/hidrografia/trechos_drenagem.parquet"
GOLD_DIR = BASE_DIR / "data/gold/hidrografia"
LAYER = "geoft_bho_trecho_drenagem"
SILVER_REPORT = "relatorio_qualidade_hidrografia.json"
GOLD_REPORT = "relatorio_execucao_hidrografia.json"
GOLD_FILES = (
    "hidrografia_territorial.parquet",
    "indicadores_hidrograficos.parquet",
    "nomenclaturas_hidrograficas.parquet",
)


def _state(path: Path) -> dict:
    stat = path.stat()
    return {
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "device": stat.st_dev,
        "inode": stat.st_ino,
    }


def _fingerprint(path: Path, use_hash: bool) -> dict:
    state = _state(path)
    result = {"path": str(path.resolve()), **state}
    if use_hash:
        with path.open("rb") as stream:
            result["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        if _state(path) != state:
            raise ValueError(f"Arquivo alterado durante a leitura: {path}")
    return result


def _assert_unchanged(path: Path, snapshot: dict) -> None:
    current = _state(path)
    if current != {key: snapshot[key] for key in current}:
        raise ValueError(f"Fonte alterada durante o processamento: {path}")


def _write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def run_pipeline(
    raw_path: str | Path = RAW_PATH,
    territories_path: str | Path = TI_SILVER_PATH,
    silver_path: str | Path = SILVER_PATH,
    gold_dir: str | Path = GOLD_DIR,
    *,
    stage: str = "completo",
    layer: str = LAYER,
    batch_size: int = 65_536,
    hash_inputs: bool = False,
) -> dict:
    """Executa Raw → Silver → Gold, ou uma das etapas isoladamente.

    Valida e prepara todas as saídas antes de publicar. Cada substituição
    é atômica no sistema de arquivos; o relatório Gold é publicado por último.
    """
    if stage not in {"completo", "silver", "gold"}:
        raise ValueError(f"Etapa não reconhecida: {stage}")
    if batch_size < 1:
        raise ValueError("batch_size deve ser positivo")
    raw_path, territories_path, silver_path, gold_dir = map(
        Path, (raw_path, territories_path, silver_path, gold_dir)
    )
    do_silver = stage in {"completo", "silver"}
    do_gold = stage in {"completo", "gold"}
    silver_report = silver_path.with_name(SILVER_REPORT)
    gold_report = gold_dir / GOLD_REPORT

    inputs = ([raw_path] if do_silver else [silver_path])
    if do_gold:
        inputs.append(territories_path)
    outputs = ([silver_path, silver_report] if do_silver else [])
    if do_gold:
        outputs += [gold_dir / name for name in GOLD_FILES] + [gold_report]
    check_paths(inputs, outputs)

    started = perf_counter()
    started_at = datetime.now(timezone.utc).isoformat()
    run_id = uuid4().hex
    snapshots = {p: _fingerprint(p, hash_inputs) for p in inputs}
    report = {
        "run_id": run_id,
        "schema_version": "0.1.0",
        "etapa": stage,
        "inicio_utc": started_at,
        "fontes": list(snapshots.values()),
    }

    with ExitStack() as stack:
        publish = []
        source_for_gold = silver_path

        if do_silver:
            silver_path.parent.mkdir(parents=True, exist_ok=True)
            temp_silver = Path(stack.enter_context(TemporaryDirectory(
                prefix=".hidrografia-", dir=silver_path.parent
            )))
            source_for_gold = temp_silver / silver_path.name
            logger.info("Silver | lendo BHO6 em lotes de %s", batch_size)
            silver_started = perf_counter()
            result = build_silver(raw_path, source_for_gold, layer=layer, batch_size=batch_size)
            report["silver"] = result
            report["silver_segundos"] = round(perf_counter() - silver_started, 3)
            staged_report = temp_silver / SILVER_REPORT
            _write_json(staged_report, {
                "run_id": run_id, "fonte": snapshots[raw_path],
                "qualidade": result, "segundos": report["silver_segundos"],
            })
            publish.extend([(source_for_gold, silver_path), (staged_report, silver_report)])

        if do_gold:
            gold_dir.mkdir(parents=True, exist_ok=True)
            temp_gold = Path(stack.enter_context(TemporaryDirectory(
                prefix=".hidrografia-", dir=gold_dir
            )))
            logger.info("Gold | cruzando trechos com todas as TIs")
            started_gold = perf_counter()
            report["gold"] = build_gold(
                source_for_gold, territories_path, temp_gold, batch_size=batch_size
            )
            report["gold_segundos"] = round(perf_counter() - started_gold, 3)
            publish.extend((temp_gold / name, gold_dir / name) for name in GOLD_FILES)

        report["segundos_total"] = round(perf_counter() - started, 3)
        report["fim_utc"] = datetime.now(timezone.utc).isoformat()
        report["status"] = "CONCLUIDO"
        report["arquivos"] = [
            {"path": str(dst.resolve()), "size_bytes": src.stat().st_size}
            for src, dst in publish
        ]
        if do_gold:
            staged_report = temp_gold / GOLD_REPORT
            _write_json(staged_report, report)
            publish.append((staged_report, gold_report))

        # O relatório e os dados existentes permanecem intocados se alguma
        # transformação falhar. Não há transação distribuída entre arquivos.
        for source, snapshot in snapshots.items():
            _assert_unchanged(source, snapshot)
        check_paths(inputs, outputs)
        for source, destination in publish:
            source.replace(destination)

    logger.info("Pipeline concluído em %.2f s", report["segundos_total"])
    return report
