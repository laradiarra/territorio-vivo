"""
Módulo de operações geométricas e geodésicas.

Responsável por encapsular funções de cálculo,
manipulação e padronização de geometrias.

Não realiza extração, persistência ou transformações
específicas das regras de negócio do Território Vivo.
"""

from pyproj import Geod
from shapely.geometry import Polygon, MultiPolygon
from shapely.geometry.polygon import orient


def calculate_area_ha(
    geometry: Polygon | MultiPolygon | None,
    geod: Geod,
) -> float:
    """
    Calcula a área geodésica de uma geometria em hectares.

    Parâmetros:
        geometry: Geometria poligonal com coordenadas
            geográficas em longitude e latitude, em graus.
        geod: Objeto que representa o elipsoide utilizado
            no cálculo, compatível com o datum da geometria.

    Retorno:
        Área geodésica em hectares ou NaN para
        geometrias ausentes ou vazias.

    Exceções:
        ValueError: Geometria inválida.
        TypeError: Tipo geométrico não suportado.
    """

    # Trata geometrias ausentes ou vazias.
    if geometry is None or geometry.is_empty:
        return float("nan")

    # Impede cálculos sobre geometrias inválidas.
    if not geometry.is_valid:
        raise ValueError("Geometria inválida.")

    if isinstance(geometry, Polygon):

        # Padroniza a orientação dos anéis do polígono.
        geometry = orient(geometry, sign=1.0)

        # Calcula a área geodésica em metros quadrados.
        area_m2, _ = geod.geometry_area_perimeter(
            geometry
        )

        # Converte metros quadrados para hectares.
        return abs(area_m2) / 10_000

    elif isinstance(geometry, MultiPolygon):

        # Calcula individualmente a área de cada
        # polígono e soma os resultados.
        return sum(
            calculate_area_ha(polygon, geod)
            for polygon in geometry.geoms
        )

    raise TypeError("Tipo geométrico não suportado.")


def to_multipolygon(
    geometry: Polygon | MultiPolygon,
) -> MultiPolygon:
    """
    Padroniza uma geometria poligonal como MultiPolygon.

    Preserva as coordenadas e os limites espaciais
    da geometria original.

    Exceções:
        TypeError: Tipo geométrico não suportado.
    """

    if isinstance(geometry, Polygon):
        return MultiPolygon([geometry])

    if isinstance(geometry, MultiPolygon):
        return geometry

    raise TypeError("Tipo geométrico não suportado.")