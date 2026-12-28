"""Interface de linha de comando da PoC 003."""

import argparse
import json
import logging
from pathlib import Path

from territorio_vivo.logs import configurar_logging

from .pipeline import (
    GOLD_DIR, HIDROGRAFIA_PATH, RAW_PATH, SILVER_PATH, run_pipeline,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="PoC 003 - Superfície de água nas terras indígenas")
    parser.add_argument("--etapa", choices=["completo", "silver", "gold"], default="completo")
    parser.add_argument("--raw", type=Path, default=RAW_PATH)
    parser.add_argument("--silver", type=Path, default=SILVER_PATH)
    parser.add_argument("--hidrografia", type=Path, default=HIDROGRAFIA_PATH)
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    args = parser.parse_args()

    configurar_logging()
    try:
        relatorio = run_pipeline(
            args.etapa, raw_path=args.raw, silver_path=args.silver,
            hidrografia_path=args.hidrografia, gold_dir=args.gold_dir,
        )
    except Exception:
        logging.exception("Pipeline interrompido.")
        return 1

    print("\nRESUMO DA EXECUÇÃO")
    print(json.dumps(relatorio, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
