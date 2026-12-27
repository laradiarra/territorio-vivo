"""Fixtures compartilhadas para testes da PoC, sem depender da base real."""

import geopandas as gpd
import pytest
from shapely.geometry import MultiPolygon, box


@pytest.fixture
def raw_tis():
    """Três feições sintéticas com o schema original da Funai."""
    return gpd.GeoDataFrame(
        {
            "gid": [1, 2, 3],
            "terrai_cod": [101, 102, 103],
            "terrai_nom": [" Terra A ", "Terra B", "Terra C"],
            "etnia_nome": [" Etnia A ", "Etnia B", "Etnia C"],
            "municipio_": ["Município A", "Município B", "Município C"],
            "uf_sigla": ["AM", "RR", "PA"],
            "superficie": [100.0, 0.0, 150.0],
            "fase_ti": ["Regularizada"] * 3,
            "modalidade": ["Tradicionalmente ocupada"] * 3,
            "reestudo_t": [" Principal ", None, "Reestudo"],
            "cr": ["Regional"] * 3,
            "faixa_fron": ["Sim", "Não", "Não"],
            "undadm_cod": [30202000000.0] * 3,
            "undadm_nom": ["Regional"] * 3,
            "undadm_sig": ["CR"] * 3,
            "dominio_un": ["t", "f", "t"],
            "data_atual": ["05/09/2023", None, "31/12/2025"],
            "epsg": [4674] * 3,
        },
        geometry=[
            box(-60, -3, -59.99, -2.99),
            MultiPolygon([box(-61, -3, -60.99, -2.99)]),
            box(-62, -3, -61.99, -2.99),
        ],
        crs="EPSG:4674",
    )
