"""Interface de linha de comando da PoC 005."""

import argparse
import json
import logging
from pathlib import Path

from territorio_vivo.logs import configurar_logging

from .contrato import ANO_FINAL, ANO_INICIAL, CODIGO_TI, DISTANCIA_KM
from .pipeline import FONTE_PATH, GOLD_DIR, SILVER_DIR, TI_SILVER_PATH, run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PoC 005 - Alertas de desmatamento")
    parser.add_argument("--etapa", choices=["completo", "silver", "gold"], default="completo")
    parser.add_argument("--codigo-ti", default=CODIGO_TI, help="padrão: %(default)s")
    parser.add_argument("--ano-inicial", type=int, default=ANO_INICIAL, help="padrão: %(default)s")
    parser.add_argument("--ano-final", type=int, default=ANO_FINAL, help="padrão: %(default)s")
    parser.add_argument(
        "--distancia-km", type=float, default=DISTANCIA_KM,
        help="entorno em quilômetros (padrão: %(default)s)",
    )
    parser.add_argument("--fonte", type=Path, default=FONTE_PATH, help="Shapefile dos alertas")
    parser.add_argument("--ti", type=Path, default=TI_SILVER_PATH)
    parser.add_argument("--silver-dir", type=Path, default=SILVER_DIR)
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    args = parser.parse_args(argv)

    configurar_logging()
    try:
        relatorio = run_pipeline(
            args.etapa,
            codigo_ti=args.codigo_ti,
            ano_inicial=args.ano_inicial,
            ano_final=args.ano_final,
            distancia_km=args.distancia_km,
            fonte_path=args.fonte,
            ti_path=args.ti,
            silver_dir=args.silver_dir,
            gold_dir=args.gold_dir,
        )
    except Exception:
        logging.exception("Pipeline interrompido.")
        return 1

    print("\nRESUMO DA EXECUÇÃO")
    print(json.dumps(relatorio, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
