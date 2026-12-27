"""Perfil de qualidade da fonte de terras indígenas da Funai.

Combina regras reutilizáveis em uma política específica deste conjunto
de dados. Não transforma, persiste nem aplica o Quality Gate.
"""

import geopandas as gpd
import pandas as pd

from territorio_vivo.quality.report import build_quality_report
from territorio_vivo.quality.rules import (
    check_completeness, check_crs, check_date_format,
    check_geometry_types, check_geometry_validity, check_positive_values,
    check_uniqueness,
)

# Lista explícita: retirar uma regra da avaliação reprova o Quality Gate.
REQUIRED_RULE_IDS = frozenset({
    "TV-DQ-001", "TV-DQ-002", "TV-DQ-003", "TV-DQ-004",
    "TV-DQ-005", "TV-DQ-006", "TV-DQ-007", "TV-DQ-008",
})


def validate_terras_indigenas(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """Executa as oito regras Raw já utilizadas na PoC 001."""
    return build_quality_report([
        check_geometry_validity(gdf),
        check_uniqueness(gdf, "terrai_cod"),
        check_completeness(gdf, ["terrai_cod", "terrai_nom"]),
        check_positive_values(gdf, "superficie"),
        check_crs(gdf, "EPSG:4674"),
        check_completeness(
            gdf, ["data_atual"], rule_id="TV-DQ-006", severity="WARNING"
        ),
        check_date_format(gdf, "data_atual", "%d/%m/%Y"),
        check_geometry_types(gdf, ["Polygon", "MultiPolygon"]),
    ])
