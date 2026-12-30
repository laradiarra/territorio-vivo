"""Recorte geodésico da drenagem por Terra Indígena e seus indicadores."""

from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import math
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import shapely as shp
from pyproj import CRS
from pyproj.exceptions import CRSError

from territorio_vivo.quality.errors import QualityError
from territorio_vivo.storage.publish import atomic_path, check_paths

from .io import geo_metadata

logger = logging.getLogger(__name__)
_CRS = CRS.from_epsg(4674)
_GEOD = _CRS.get_geod()
_TI = ["codigo_ti", "nome_ti", "ufs", "area_calculada_ha", "geometry"]
_SOURCE = [
    ("drn_pk", pa.int64()),
    ("cotrecho", pa.int64()),
    ("cocursodag", pa.string()),
    ("cobacia", pa.string()),
    ("nustrahler", pa.int32()),
    ("dedominial", pa.string()),
    ("dsversao", pa.string()),
]
OUTPUT_FILES = (
    "hidrografia_territorial.parquet",
    "indicadores_hidrograficos.parquet",
    "nomenclaturas_hidrograficas.parquet",
)
_SILVER = [field for field, _ in _SOURCE] + ["noriocomp", "nooriginal", "is_coastline", "geometry"]
_DETAIL = pa.schema(
    [
        ("codigo_ti", pa.string()),
        *_SOURCE,
        ("nome_hidrografico", pa.string()),
        ("comprimento_km", pa.float64()),
        ("geometry", pa.binary()),
    ],
    metadata=geo_metadata(),
)
_NAMES = pa.schema([
    ("codigo_ti", pa.string()),
    ("nome_hidrografico", pa.string()),
    ("qtd_trechos", pa.int64()),
    ("extensao_km", pa.float64()),
])


@contextmanager
def _open_geo(path: Path, columns: list[str]):
    # pre_buffer=False: o padrão retém na memória o arquivo inteiro já percorrido.
    with pq.ParquetFile(path, pre_buffer=False) as file:
        _check_geo(file, path, columns)
        yield file


def _check_geo(file: pq.ParquetFile, path: Path, columns: list[str]) -> None:
    missing = set(columns) - set(file.schema_arrow.names)
    if missing:
        raise QualityError(f"{path}: colunas ausentes: {sorted(missing)}")
    try:
        geo = json.loads((file.schema_arrow.metadata or {})[b"geo"])
        field = geo["columns"]["geometry"]
        crs = CRS.from_user_input(field["crs"])
        valid = geo["primary_column"] == "geometry" and field["encoding"] == "WKB"
    except (ValueError, TypeError, KeyError, CRSError) as exc:
        raise QualityError(f"{path}: metadados GeoParquet ou CRS inválidos") from exc
    if not valid or not crs.equals(_CRS, ignore_axis_order=True):
        raise QualityError(f"{path}: esperado GeoParquet WKB em EPSG:4674")
    if not file.metadata.num_rows:
        raise QualityError(f"{path}: insumo vazio")


def _territories(path: Path) -> tuple[pa.Table, np.ndarray]:
    with _open_geo(path, _TI) as file:
        table = file.read(columns=_TI)
    codes = table["codigo_ti"].to_pylist()
    if any(not isinstance(c, str) or not c.strip() for c in codes) or len(set(codes)) != len(codes):
        raise QualityError("codigo_ti deve ser texto não vazio e único por TI")
    area = table["area_calculada_ha"].to_numpy()
    if not np.all(np.isfinite(area) & (area > 0)):
        raise QualityError("area_calculada_ha deve ser finita e positiva")
    shapes = shp.from_wkb(table["geometry"].to_numpy(), on_invalid="ignore")
    polygon = np.isin(shp.get_type_id(shapes), [shp.GeometryType.POLYGON, shp.GeometryType.MULTIPOLYGON])
    if not np.all(polygon & shp.is_valid(shapes) & ~shp.is_empty(shapes)):
        raise QualityError("Geometria de TI ausente, vazia, inválida ou não poligonal")
    shp.prepare(shapes)
    # O Parquet de indicadores não deve herdar referências à geometria removida.
    return table.drop(["geometry"]).replace_schema_metadata(None), shapes


def _line_parts(shape):
    """Descarta contatos pontuais, inclusive em coleções aninhadas."""
    if shape.is_empty:
        return
    if shape.geom_type == "LineString":
        yield shape
    elif shape.geom_type in ("GeometryCollection", "MultiLineString"):
        for part in shape.geoms:
            yield from _line_parts(part)


def _clip(lines: np.ndarray, polygons: np.ndarray, tree: shp.STRtree):
    # As TIs preparadas precisam estar à esquerda dos predicados. A fronteira
    # pertence a cada TI incidente. Não dissolvemos sobreposições entre TIs.
    src, ti = tree.query(lines)
    hits = shp.intersects(polygons[ti], lines[src])
    src, ti = src[hits], ti[hits]
    clipped = lines[src]
    crossing = ~shp.covers(polygons[ti], clipped)
    clipped[crossing] = shp.intersection(polygons[ti[crossing]], clipped[crossing])
    for i in np.flatnonzero(shp.get_type_id(clipped) == shp.GeometryType.GEOMETRYCOLLECTION):
        parts = list(_line_parts(clipped[i]))
        clipped[i] = parts[0] if len(parts) == 1 else shp.MultiLineString(parts)
    linear = np.isin(shp.get_type_id(clipped), [shp.GeometryType.LINESTRING, shp.GeometryType.MULTILINESTRING])
    keep = linear & ~shp.is_empty(clipped)
    return src[keep], ti[keep], clipped[keep]


def _labels(rows: pa.RecordBatch) -> pa.Array:
    # Preserva caixa e acentos. Os rótulos não identificam rios distintos.
    primary = pc.utf8_trim_whitespace(rows["noriocomp"])
    fallback = pc.utf8_trim_whitespace(rows["nooriginal"])
    name = pc.if_else(pc.fill_null(pc.equal(primary, ""), True), fallback, primary)
    return pc.if_else(pc.equal(name, ""), None, name)


def _detail(batch, codes, polygons, tree):
    lines = shp.from_wkb(batch["geometry"].to_numpy(zero_copy_only=False), on_invalid="ignore")
    linear = np.isin(shp.get_type_id(lines), [shp.GeometryType.LINESTRING, shp.GeometryType.MULTILINESTRING])
    if not np.all(linear & ~shp.is_empty(lines) & shp.is_valid(lines)) or batch["cotrecho"].null_count:
        raise QualityError("Silver contém geometria ausente, inválida, vazia, não linear ou cotrecho nulo")
    # O índice permite filtrar a costa sem copiar os atributos e o WKB do lote.
    inland = np.flatnonzero(~batch["is_coastline"].to_numpy(zero_copy_only=False))
    src, ti, clipped = _clip(lines[inland], polygons, tree)
    if not len(src):
        return None
    km = np.fromiter((_GEOD.geometry_length(g) / 1000 for g in clipped), dtype=float, count=len(src))
    if not np.all(np.isfinite(km) & (km > 0)):
        raise QualityError("Comprimento geodésico inválido no recorte")
    rows = batch.select([c for c, _ in _SOURCE] + ["noriocomp", "nooriginal"]).take(inland[src])
    return pa.Table.from_arrays(
        [codes.take(ti), *(rows[c] for c, _ in _SOURCE), _labels(rows), km, shp.to_wkb(clipped)],
        schema=_DETAIL,
    )


def _summarize(path: Path, territories: pa.Table, batch_size: int):
    """Relê apenas três colunas. A memória cresce com os pares TI/rótulo."""
    codes = territories["codigo_ti"].to_pylist()
    by_ti = {code: {} for code in codes}
    km_total = 0.0
    keys = ["codigo_ti", "nome_hidrografico"]
    with pq.ParquetFile(path, pre_buffer=False) as file:
        pairs = file.metadata.num_rows
        for batch in file.iter_batches(batch_size=batch_size, columns=[*keys, "comprimento_km"]):
            km_total += pc.sum(batch["comprimento_km"]).as_py()
            grouped = pa.Table.from_batches([batch]).group_by(keys, use_threads=False).aggregate(
                [("comprimento_km", "count"), ("comprimento_km", "sum")]
            )
            for code, label, n, km in zip(*(col.to_pylist() for col in grouped.columns)):
                before_n, before_km = by_ti[code].get(label, (0, 0.0))
                by_ti[code][label] = (before_n + n, before_km + km)

    names, indicators = [], []
    for code, area in zip(codes, territories["area_calculada_ha"].to_pylist()):
        labels = by_ti[code]
        unnamed_n, unnamed_km = labels.pop(None, (0, 0.0))
        named_n = sum(n for n, _ in labels.values())
        named_km = math.fsum(km for _, km in labels.values())
        count = named_n + unnamed_n
        km = named_km + unnamed_km
        indicators.append({
            "qtd_trechos": count,
            "extensao_km": km,
            "qtd_trechos_nomeados": named_n,
            "qtd_trechos_sem_nome": unnamed_n,
            "extensao_nomeada_km": named_km,
            "extensao_sem_nome_km": unnamed_km,
            "percentual_trechos_nomeados": 100 * (named_n / count) if count else None,
            "percentual_extensao_nomeada": 100 * (named_km / km) if km else None,
            "qtd_nomes_distintos": len(labels),
            "densidade_km_por_km2": km / (area / 100),
            "status_hidrografia": "COM_DRENAGEM_MAPEADA" if count else "SEM_DRENAGEM_MAPEADA",
        })
        for label, (n, length) in sorted(labels.items()):
            names.append((code, label, n, length))

    output = territories
    for field in indicators[0]:
        dtype = pa.float64() if field.startswith("percentual_") else None
        output = output.append_column(field, pa.array([r[field] for r in indicators], type=dtype))
    if pc.sum(output["qtd_trechos"]).as_py() != pairs or not math.isclose(
        pc.sum(output["extensao_km"]).as_py(), km_total, rel_tol=1e-10
    ):
        raise QualityError("Contagem ou extensão dos indicadores diverge do detalhe territorial")
    labels_table = pa.Table.from_arrays(
        [[row[i] for row in names] for i in range(len(_NAMES))], schema=_NAMES
    )
    with_lines = sum(r["qtd_trechos"] > 0 for r in indicators)
    metrics = {
        "terras_indigenas": len(codes),
        "tis_com_drenagem": with_lines,
        "tis_sem_drenagem": len(codes) - with_lines,
        "tis_com_drenagem_nomeada": sum(r["qtd_trechos_nomeados"] > 0 for r in indicators),
        "pares_ti_trecho": pairs,
        "pares_ti_nome": len(names),
        "extensao_km": km_total,
    }
    return output, labels_table, metrics


def build_gold(
    silver_path: str | Path,
    territories_path: str | Path,
    output_dir: str | Path,
    *,
    batch_size: int = 65536,
) -> dict[str, int | float]:
    """Produz detalhe linear, indicadores de todas as TIs e rótulos por TI."""
    if batch_size < 1:
        raise ValueError("batch_size deve ser positivo")
    source, land, dest = Path(silver_path), Path(territories_path), Path(output_dir)
    detail, indicators, names = (dest / name for name in OUTPUT_FILES)
    check_paths([source, land], [detail, indicators, names])

    territories, polygons = _territories(land)
    tree = shp.STRtree(polygons)
    # Nenhum destino é substituído antes de concluir e conferir as três tabelas.
    with (
        atomic_path(detail) as tmp_detail,
        atomic_path(indicators) as tmp_indicators,
        atomic_path(names) as tmp_names,
        _open_geo(source, _SILVER) as file,
    ):
        coast = processed = pairs = 0
        total = file.metadata.num_rows
        next_log = 500_000
        with pq.ParquetWriter(tmp_detail, _DETAIL, compression="zstd") as writer:
            for batch in file.iter_batches(batch_size=batch_size, columns=_SILVER):
                flags = batch["is_coastline"]
                if flags.null_count or not pa.types.is_boolean(flags.type):
                    raise QualityError("is_coastline deve ser booleano e não nulo na Silver")
                coast += pc.sum(flags).as_py()
                rows = _detail(batch, territories["codigo_ti"], polygons, tree)
                if rows is not None:
                    writer.write_table(rows)
                    pairs += rows.num_rows
                processed += batch.num_rows
                if processed >= next_log or processed == total:
                    logger.info("Gold | %s/%s trechos lidos, %s pares TI/trecho", processed, total, pairs)
                    next_log = (processed // 500_000 + 1) * 500_000
        summary, labels, metrics = _summarize(tmp_detail, territories, batch_size)
        if processed != total or pairs != metrics["pares_ti_trecho"]:
            raise QualityError("Contagem divergente na leitura da Silver ou na gravação do detalhe")
        pq.write_table(summary, tmp_indicators, compression="zstd")
        pq.write_table(labels, tmp_names, compression="zstd")
        metrics.update(trechos_lidos=processed, linhas_de_costa_excluidas=coast)
        check_paths([source, land], [detail, indicators, names])
    return metrics
