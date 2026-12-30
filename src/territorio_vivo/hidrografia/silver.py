"""Ingestão em lotes dos trechos da BHO6 em GeoParquet (SIRGAS 2000)."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pyogrio
import shapely
from pyproj import CRS

from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.publish import atomic_path, check_paths

from .io import geo_metadata

logger = logging.getLogger(__name__)

DEFAULT_LAYER = "geoft_bho_trecho_drenagem"
_IDS = ("drn_pk", "cotrecho")
_CODES = ("cocursodag", "cobacia")
_ASSINATURA_SQLITE = b"SQLite format 3\x00"
_REQUIRED = {*_IDS, *_CODES, "nucomptrec", "dedominial", "geometry"}
_TYPES = {
    "drn_pk": pa.int64(),
    "cotrecho": pa.int64(),
    "cocursodag": pa.string(),
    "cobacia": pa.string(),
    "nucomptrec": pa.float64(),
    "noriocomp": pa.string(),
    "nooriginal": pa.string(),
    "nustrahler": pa.int32(),
    "dedominial": pa.string(),
    "dsversao": pa.string(),
    "geometry": pa.binary(),
}


def _columns(schema: pa.Schema, geom: str) -> dict[str, str]:
    """Identifica os nomes originais antes da conversão para minúsculas."""
    names = {}
    for field in schema:
        key = "geometry" if field.name == geom else field.name.lower()
        if key in names or key == "is_coastline":
            raise QualityError(f"Coluna duplicada ou reservada: {key}")
        names[key] = field.name
        if key in _CODES and not (
            pa.types.is_string(field.type) or pa.types.is_large_string(field.type)
        ):
            raise QualityError(f"{key} deve ser texto para preservar zeros à esquerda")
    missing = _REQUIRED.difference(names)
    if missing or geom not in schema.names:
        raise QualityError(f"Colunas obrigatórias ausentes: {sorted(missing or {'geometry'})}")
    return names


def _normalize(batch: pa.RecordBatch, names: dict[str, str]) -> pa.RecordBatch:
    columns = {}
    for key, original in names.items():
        values = batch.column(original)
        if pa.types.is_string(values.type) or pa.types.is_large_string(values.type):
            values = pc.utf8_trim_whitespace(values)
            empty = pc.match_substring_regex(values, r"(?i)^(null)?$")
            values = pc.if_else(empty, pa.scalar(None, type=values.type), values)
        try:
            columns[key] = pc.cast(values, _TYPES[key], safe=True) if key in _TYPES else values
        except pa.ArrowException as exc:
            raise QualityError(f"Tipo ou valor inválido em {key}: {exc}") from exc
    for field, dtype in _TYPES.items():
        if field not in columns:
            columns[field] = pa.nulls(batch.num_rows, type=dtype)
    columns["is_coastline"] = pc.fill_null(
        pc.equal(pc.utf8_lower(columns["dedominial"]), "linha de costa"), False
    )
    # Os metadados GeoArrow do GDAL não são necessários no campo WKB do GeoParquet.
    return pa.record_batch(columns)


def _validate(batch: pa.RecordBatch, start: int) -> None:
    for name in (*_IDS, "nucomptrec", "geometry"):
        if batch.column(name).null_count:
            raise QualityError(f"{name} nulo no lote da linha {start + 1}")
    km = batch.column("nucomptrec").to_numpy()
    if not np.all(np.isfinite(km) & (km > 0)):
        raise QualityError(f"nucomptrec não finito ou não positivo no lote da linha {start + 1}")
    lines = shapely.from_wkb(batch.column("geometry").to_numpy(False), on_invalid="ignore")
    valid = (
        np.isin(shapely.get_type_id(lines), [shapely.GeometryType.LINESTRING,
                                              shapely.GeometryType.MULTILINESTRING])
        & ~shapely.is_empty(lines)
        & shapely.is_valid(lines)
    )
    if not valid.all():
        i = int(np.argmin(valid))
        raise QualityError(
            f"Geometria inválida, vazia ou não linear na linha {start + i + 1}, "
            f"cotrecho={batch.column('cotrecho')[i].as_py()}"
        )


def _check_ids(path: Path, expected: int, batch_size: int) -> None:
    """Valida o arquivo gravado. Uma chave por vez em disco, 8 bytes por trecho."""
    with pq.ParquetFile(path, pre_buffer=False) as file:
        if file.metadata.num_rows != expected:
            raise QualityError("Contagem divergente após escrita do GeoParquet")
        for key in _IDS:
            with tempfile.TemporaryFile(dir=path.parent) as tmp:
                ids = np.memmap(tmp, mode="w+", dtype=np.int64, shape=(expected,))
                try:
                    offset = 0
                    for batch in file.iter_batches(batch_size=batch_size, columns=[key]):
                        ids[offset : offset + len(batch)] = batch.column(0).to_numpy()
                        offset += len(batch)
                    if offset != expected:
                        raise QualityError(f"Contagem divergente ao verificar {key}")
                    ids.sort()
                    for start in range(1, expected, batch_size):
                        stop = min(start + batch_size, expected)
                        duplicate = ids[start:stop] == ids[start - 1 : stop - 1]
                        if duplicate.any():
                            raise QualityError(f"{key} duplicado: {ids[start + duplicate.argmax()]}")
                finally:
                    del ids


def _count(report: dict, batch: pa.RecordBatch) -> None:
    coast = batch.column("is_coastline")
    length = batch.column("nucomptrec")
    report["rows"] += len(batch)
    report["coastline_rows"] += pc.sum(coast).as_py()
    report["length_km"] += pc.sum(length).as_py()
    report["inland_length_km"] += pc.sum(pc.filter(length, pc.invert(coast))).as_py() or 0.0
    report["missing_names"] += pc.coalesce(
        batch.column("noriocomp"), batch.column("nooriginal")
    ).null_count
    for field in (*_CODES, "nustrahler", "dedominial"):
        report[f"missing_{field}"] += batch.column(field).null_count


def build_silver(
    source: Path | str,
    output: Path | str,
    *,
    layer: str = DEFAULT_LAYER,
    batch_size: int = 65_536,
) -> dict:
    """Normaliza a BHO6 e publica a Silver após verificar contagem e unicidade global."""
    source, output = Path(source), Path(output)
    check_paths([source], [output])
    if batch_size < 1:
        raise ValueError("batch_size deve ser positivo")
    with source.open("rb") as stream:
        if stream.read(len(_ASSINATURA_SQLITE)) != _ASSINATURA_SQLITE:
            raise QualityError(f"O arquivo não é um GeoPackage: {source}")
    try:
        info = pyogrio.read_info(source, layer=layer, force_feature_count=True)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as exc:
        raise QualityError(f"GeoPackage ou camada inválida: {source} / {layer}") from exc
    if info["driver"] != "GPKG":
        raise QualityError("A origem deve ser um GeoPackage")
    if not info["crs"] or CRS.from_user_input(info["crs"]).to_epsg() != 4674:
        raise QualityError(f"CRS inválido: {info['crs']}. Esperado EPSG:4674")
    report = {
        "layer": layer, "crs": "EPSG:4674", "source_rows": int(info["features"]),
        "rows": 0, "coastline_rows": 0, "length_km": 0.0, "inland_length_km": 0.0,
        "missing_names": 0, "missing_cocursodag": 0, "missing_cobacia": 0,
        "missing_nustrahler": 0, "missing_dedominial": 0, "warnings": [],
    }
    # Um GPKG pode armazenar drn_pk como FID. O GDAL o omite por padrão.
    fid = (info.get("fid_column") or "").lower()
    with atomic_path(output) as staging:
        with pyogrio.open_arrow(
            source, layer=layer, batch_size=batch_size, use_pyarrow=True, return_fids=fid in _IDS
        ) as (meta, reader):
            names = _columns(reader.schema, meta["geometry_name"] or "wkb_geometry")
            for field in sorted(set(_TYPES) - names.keys()):
                report["warnings"].append(f"Campo opcional ausente, preenchido com nulos: {field}")
            schema = pa.schema(
                [pa.field(k, _TYPES.get(k, reader.schema.field(v).type)) for k, v in names.items()]
                + [pa.field(k, t) for k, t in _TYPES.items() if k not in names]
                + [pa.field("is_coastline", pa.bool_())],
                metadata=geo_metadata(),
            )
            report["columns"] = schema.names
            with pq.ParquetWriter(staging, schema, compression="zstd", use_dictionary=[
                name for name in schema.names if name not in {"geometry", *_IDS}
            ]) as writer:
                next_progress = 500_000
                for raw in reader:
                    if not len(raw):
                        continue
                    batch = _normalize(raw, names)
                    _validate(batch, report["rows"])
                    _count(report, batch)
                    writer.write_batch(batch)
                    if report["rows"] >= next_progress:
                        logger.info("Silver | %s/%s trechos", report["rows"], report["source_rows"])
                        next_progress += 500_000
        if not report["rows"]:
            raise QualityError("A camada de trechos está vazia")
        if report["source_rows"] >= 0 and report["source_rows"] != report["rows"]:
            raise QualityError("A contagem de trechos difere da informada pelo GeoPackage")
        logger.info("Silver | %s trechos escritos; conferindo chaves", report["rows"])
        _check_ids(staging, report["rows"], batch_size)
        check_paths([source], [output])
    report["inland_rows"] = report["rows"] - report["coastline_rows"]
    report["unique_ids"] = list(_IDS)
    report["status"] = "ok"
    for key, count in report.items():
        if key.startswith("missing_") and count:
            field = "nome" if key == "missing_names" else key.removeprefix("missing_")
            report["warnings"].append(f"{count} trecho(s) sem {field}")
    return report
