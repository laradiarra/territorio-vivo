"""Interface de linha de comando da PoC 004."""

import argparse
import json
import logging
from pathlib import Path

from territorio_vivo.logs import configurar_logging

from .contrato import ANO_FINAL, ANO_INICIAL, BUFFER_M, CODIGO_TI, TOLERANCIA_SEM_DADOS_PCT
from .pipeline import GOLD_DIR, LEGENDA_PATH, SILVER_DIR, TI_SILVER_PATH, run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PoC 004 - Dinâmica do uso e cobertura da terra")
    parser.add_argument("--etapa", choices=["completo", "silver", "gold"], default="completo")
    parser.add_argument("--codigo-ti", default=CODIGO_TI, help="padrão: %(default)s")
    parser.add_argument("--ano-inicial", type=int, default=ANO_INICIAL, help="padrão: %(default)s")
    parser.add_argument("--ano-final", type=int, default=ANO_FINAL, help="padrão: %(default)s")
    parser.add_argument(
        "--buffer-m", type=float, default=BUFFER_M, help="entorno em metros (padrão: %(default)s)"
    )
    parser.add_argument("--raster-inicial", type=Path, help="GeoTIFF do ano inicial")
    parser.add_argument("--raster-final", type=Path, help="GeoTIFF do ano final")
    parser.add_argument("--legenda", type=Path, default=LEGENDA_PATH)
    parser.add_argument("--ti", type=Path, default=TI_SILVER_PATH)
    parser.add_argument("--silver-dir", type=Path, default=SILVER_DIR)
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    parser.add_argument(
        "--tolerancia-sem-dados", type=float, default=TOLERANCIA_SEM_DADOS_PCT,
        help="percentual máximo de NoData na área de estudo (padrão: %(default)s)",
    )
    args = parser.parse_args(argv)

    configurar_logging()
    try:
        relatorio = run_pipeline(
            args.etapa,
            codigo_ti=args.codigo_ti,
            ano_inicial=args.ano_inicial,
            ano_final=args.ano_final,
            buffer_m=args.buffer_m,
            raster_inicial=args.raster_inicial,
            raster_final=args.raster_final,
            legenda_path=args.legenda,
            ti_path=args.ti,
            silver_dir=args.silver_dir,
            gold_dir=args.gold_dir,
            tolerancia_sem_dados_pct=args.tolerancia_sem_dados,
        )
    except Exception:
        logging.exception("Pipeline interrompido.")
        return 1

    print("\nRESUMO DA EXECUÇÃO")
    print(json.dumps(relatorio, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
