"""
Testes automatizados das operações geométricas
e geodésicas do Território Vivo.
"""

import math

import pytest
from pyproj import Geod
from shapely.geometry import Polygon, MultiPolygon

from territorio_vivo.processing.geometry import (
    calculate_area_ha,
    to_multipolygon,
)

def test_calculate_polygon_area():
    """Confere a área em hectares com uma referência conhecida."""

    polygon = Polygon([
        (0, 0),
        (1, 0),
        (1, 1),
        (0, 1),
    ])

    geod = Geod(ellps="GRS80")

    area = calculate_area_ha(polygon, geod)

    # No equador, 1° mede cerca de 111,320 km (longitude)
    # por 110,574 km (latitude); 1 km² equivale a 100 ha.
    assert area == pytest.approx(111.320 * 110.574 * 100, rel=1e-3)


def test_calculate_area_subtracts_holes():
    """Desconta os buracos mesmo com anéis no mesmo sentido."""

    shell = [(0, 0), (1, 0), (1, 1), (0, 1)]
    hole = [(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)]
    geod = Geod(ellps="GRS80")

    area = calculate_area_ha(Polygon(shell, [hole]), geod)

    expected = (
        calculate_area_ha(Polygon(shell), geod)
        - calculate_area_ha(Polygon(hole), geod)
    )
    assert area == pytest.approx(expected)


def test_calculate_missing_geometry():
    """Verifica o tratamento de geometrias ausentes."""

    geod = Geod(ellps="GRS80")

    area = calculate_area_ha(None, geod)

    assert math.isnan(area)


def test_calculate_invalid_geometry():
    """Verifica a rejeição de geometrias inválidas."""

    polygon = Polygon([
        (0, 0),
        (1, 1),
        (1, 0),
        (0, 1),
    ])

    geod = Geod(ellps="GRS80")

    with pytest.raises(ValueError):
        calculate_area_ha(polygon, geod)


def test_to_multipolygon():
    """Verifica a conversão sem alteração espacial."""

    polygon = Polygon([
        (0, 0),
        (1, 0),
        (1, 1),
        (0, 1),
    ])

    result = to_multipolygon(polygon)

    assert isinstance(result, MultiPolygon)
    assert result.equals(polygon)