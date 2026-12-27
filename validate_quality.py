"""Executa somente a avaliação de qualidade Raw da PoC 001.

Reutiliza o mesmo perfil de regras usado pelo pipeline de produção.
"""

from territorio_vivo.config import TI_RAW_ENCODING, TI_RAW_PATH
from territorio_vivo.ingestion.extract import read_shapefile
from territorio_vivo.quality.gate import enforce_quality_gate
from territorio_vivo.quality.report import summarize_quality
from territorio_vivo.quality.territorio import REQUIRED_RULE_IDS, validate_terras_indigenas


def main():
    gdf = read_shapefile(TI_RAW_PATH, encoding=TI_RAW_ENCODING)
    report = validate_terras_indigenas(gdf)
    print("\nRELATÓRIO DE QUALIDADE\n")
    print(report.to_string(index=False))
    print("\nRESUMO\n")
    print(summarize_quality(report))
    enforce_quality_gate(report, required_rules=REQUIRED_RULE_IDS)
    print("\nQUALITY GATE: APROVADO")


if __name__ == "__main__":
    main()
