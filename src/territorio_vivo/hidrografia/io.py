"""Metadados GeoParquet da hidrografia e infraestrutura de publicação utilizada."""

from __future__ import annotations

import json
from collections.abc import Iterable

from pyproj import CRS

from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.publish import atomic_path, check_paths

__all__ = ["QualityError", "atomic_path", "check_paths", "geo_metadata"]


def geo_metadata(
    geometry_types: Iterable[str] = (), *, geometry_column: str = "geometry", epsg: int = 4674
) -> dict[bytes, bytes]:
    """Metadados GeoParquet 1.0. Tipos desconhecidos antes do streaming usam []."""
    geo = {
        "version": "1.0.0",
        "primary_column": geometry_column,
        "columns": {
            geometry_column: {
                "encoding": "WKB",
                "geometry_types": sorted(set(geometry_types)),
                "crs": CRS.from_epsg(epsg).to_json_dict(),
            }
        },
    }
    return {b"geo": json.dumps(geo, ensure_ascii=False).encode("utf-8")}
