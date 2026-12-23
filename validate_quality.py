"""
Validação integrada do subsistema de qualidade
com os dados reais de terras indígenas da Funai.

Script temporário para validação da PoC 001.
"""

from territorio_vivo.config import TI_RAW_PATH
from territorio_vivo.ingestion.extract import read_vector_file

from territorio_vivo.quality.rules import (
    check_geometry_validity,
    check_uniqueness,
    check_completeness,
    check_positive_values,
    check_crs,
    check_date_format,
    check_geometry_types,
)

from territorio_vivo.quality.report import (
    build_quality_report,
    summarize_quality,
)

from territorio_vivo.quality.gate import (
    enforce_quality_gate,
)


def main():
    """Executa a validação integrada dos dados brutos."""

    # 1. Extração dos dados.
    gdf = read_vector_file(
        TI_RAW_PATH,
        encoding="Windows-1252",
    )

    # 2. Execução das regras de qualidade.
    results = [
        check_geometry_validity(gdf),

        check_uniqueness(
            gdf, "terrai_cod"
        ),

        check_completeness(
            gdf, ["terrai_cod", "terrai_nom"]
        ),

        check_positive_values(
            gdf, "superficie"
        ),

        check_crs(
            gdf, "EPSG:4674"
        ),

        check_completeness(
            gdf,
            ["data_atual"],
            rule_id="TV-DQ-006",
            severity="WARNING",
        ),

        check_date_format(
            gdf, "data_atual", "%d/%m/%Y"
        ),

        check_geometry_types(
            gdf, ["Polygon", "MultiPolygon"]
        ),
    ]

    # 3. Consolidação dos resultados.
    report = build_quality_report(results)

    # 4. Apresentação do relatório.
    print("\nRELATÓRIO DE QUALIDADE\n")
    print(report.to_string(index=False))

    # 5. Apresentação do resumo.
    print("\nRESUMO\n")
    print(summarize_quality(report))

    # 6. Aplicação do Quality Gate.
    enforce_quality_gate(report)

    print("\nQUALITY GATE: APROVADO")


if __name__ == "__main__":
    main()