"""Orquestra a PoC 001 de terras indígenas.

É o ponto de integração: coordena módulos independentes, aplica o
Quality Gate, valida a Silver e publica o GeoParquet. Não implementa
as operações de geoprocessamento nem as regras de qualidade.
"""

import argparse
import logging
from pathlib import Path

from territorio_vivo.config import TI_RAW_ENCODING, TI_RAW_PATH, TI_SILVER_PATH
from territorio_vivo.ingestion.extract import read_shapefile
from territorio_vivo.logs import configurar_logging
from territorio_vivo.processing.transform import (
    transform_terras_indigenas, validate_silver,
)
from territorio_vivo.quality.gate import enforce_quality_gate
from territorio_vivo.quality.report import summarize_quality
from territorio_vivo.quality.territorio import (
    REQUIRED_RULE_IDS, validate_terras_indigenas,
)
from territorio_vivo.storage.geoparquet import write_geoparquet
from territorio_vivo.storage.publish import atomic_path


logger = logging.getLogger(__name__)


def _overwrites_source(destination: Path, raw_path: Path) -> bool:
    """Indica se o destino atinge algum componente do Shapefile de entrada.

    Os componentes (.shp, .dbf, .shx, .prj etc.) compartilham pasta e
    nome-base. Nomes ainda inexistentes também são reservados: criar um
    .cpg, por exemplo, mudaria a interpretação da fonte.
    """
    prefix = f"{raw_path.stem}.".casefold()
    resolved = destination.resolve()
    if (
        resolved.parent == raw_path.parent.resolve()
        and resolved.name.casefold().startswith(prefix)
    ):
        return True

    # samefile também reconhece links simbólicos e hard links.
    return destination.exists() and any(
        destination.samefile(component)
        for component in raw_path.parent.glob("*")
        if component.name.casefold().startswith(prefix) and component.exists()
    )


def run_pipeline(
    raw_path: str | Path = TI_RAW_PATH,
    silver_path: str | Path = TI_SILVER_PATH,
    *,
    report_path: str | Path | None = None,
    compression: str = "zstd",
) -> dict:
    """Executa Raw → Quality Gate → Silver → GeoParquet.

    Retorna o resumo da execução e os destinos gerados.
    Se o gate reprovar, o relatório Raw permanece disponível, mas
    nenhum GeoParquet Silver novo é publicado.
    """
    raw_path = Path(raw_path)
    silver_path = Path(silver_path)
    report_path = (
        Path(report_path) if report_path is not None
        else silver_path.with_name("relatorio_qualidade.csv")
    )
    if len({raw_path.resolve(), silver_path.resolve(), report_path.resolve()}) != 3:
        raise ValueError("Entrada Raw e destinos Silver/relatório devem ser distintos.")
    for destination in (silver_path, report_path):
        if _overwrites_source(destination, raw_path):
            raise ValueError(f"O destino sobrescreveria a fonte Raw: {destination}")

    logger.info("1/5 Extraindo: %s", raw_path)
    raw = read_shapefile(raw_path, encoding=TI_RAW_ENCODING)
    logger.info("Registros extraídos: %d", len(raw))

    logger.info("2/5 Avaliando qualidade Raw")
    report = validate_terras_indigenas(raw)
    # Atômico: uma falha de escrita não trunca o relatório anterior.
    with atomic_path(report_path) as staging:
        report.to_csv(staging, index=False, encoding="utf-8-sig")
    summary = summarize_quality(report)
    logger.info("Qualidade: %s", summary)
    logger.info("Relatório: %s", report_path)
    enforce_quality_gate(report, required_rules=REQUIRED_RULE_IDS)
    logger.info("Quality Gate: APROVADO")

    logger.info("3/5 Transformando camada Silver")
    silver = transform_terras_indigenas(raw)

    logger.info("4/5 Validando invariantes Silver")
    validate_silver(raw, silver)

    logger.info("5/5 Persistindo e verificando GeoParquet")
    path = write_geoparquet(silver, silver_path, compression=compression)
    logger.info("Pipeline concluído: %s", path)
    return {
        "registros": len(silver),
        "colunas": len(silver.columns),
        "qualidade": summary,
        "silver_path": path,
        "report_path": report_path,
    }


def main() -> int:
    """Interface de linha de comando; retorna código 1 em caso de falha."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=TI_RAW_PATH)
    parser.add_argument("--silver", type=Path, default=TI_SILVER_PATH)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--compression", default="zstd")
    args = parser.parse_args()

    configurar_logging()
    try:
        result = run_pipeline(
            args.raw, args.silver, report_path=args.report,
            compression=args.compression,
        )
    except Exception:
        logger.exception("Pipeline interrompido.")
        return 1

    print("\nRESUMO DA EXECUÇÃO")
    for name, value in result.items():
        print(f"{name}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
