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
    """Verifica se um polígono possui área positiva."""

    polygon = Polygon([
        (0, 0),
        (1, 0),
        (1, 1),
        (0, 1),
    ])

    geod = Geod(ellps="GRS80")

    area = calculate_area_ha(polygon, geod)

    assert area > 0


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