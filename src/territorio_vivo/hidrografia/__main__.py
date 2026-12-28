"""Interface de linha de comando da PoC 002."""

import argparse
import json
import logging
from pathlib import Path

from .pipeline import GOLD_DIR, LAYER, RAW_PATH, SILVER_PATH, TI_SILVER_PATH, run_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--etapa", choices=["completo", "silver", "gold"], default="completo")
    parser.add_argument("--raw", type=Path, default=RAW_PATH)
    parser.add_argument("--ti", type=Path, default=TI_SILVER_PATH)
    parser.add_argument("--silver", type=Path, default=SILVER_PATH)
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    parser.add_argument("--layer", default=LAYER)
    parser.add_argument("--batch-size", type=int, default=65_536)
    parser.add_argument("--sha256", action="store_true", help="Calcula SHA-256 das fontes da execução")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    try:
        report = run_pipeline(
            args.raw, args.ti, args.silver, args.gold_dir,
            stage=args.etapa, layer=args.layer, batch_size=args.batch_size,
            hash_inputs=args.sha256,
        )
    except Exception:
        logging.exception("Pipeline interrompido.")
        return 1

    print("\nRESUMO DA EXECUÇÃO")
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
