"""The Power BI project as a zip: a .pbip file, the SemanticModel (TMDL) and Report (PBIR) folders,
the data as one Parquet file, and a README. Every JSON file is checked against Microsoft's published
schema (pinned in schemas/) before the zip is returned; a file that fails stops the export.
"""

import io
import json
import os
import re
import zipfile
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from jsonschema import validators
from referencing import Registry, Resource

from backend.studio import pages
from backend.studio.charts import histogram
from backend.studio.powerbi import dax_map, pbir, pbir_charts, tmdl
from backend.studio.spec import Spec, lookup_field, relationship_of, used_lookup_fields, used_tables

SCHEMAS = Path(__file__).parent / "schemas"
PREFIX = "https://developer.microsoft.com/json-schemas/fabric/"
PINNED_DESKTOP = (
    "2.161.732.0"  # Power BI Desktop (Microsoft Store build) this export was written against
)
LIMIT_MB = int(os.environ.get("PRISM_STUDIO_POWERBI_MB", "200"))
PBIR_VERSION = "4.0"  # definition.pbir (definitionProperties 2.0.0)
PBISM_VERSION = "4.2"  # definition.pbism


class ExportRefused(Exception):
    """The dashboard cannot be exported as it is; `reasons` are sentences for the person."""

    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


@lru_cache(maxsize=1)
def _registry() -> Registry:
    def retrieve(uri: str):
        path = SCHEMAS / uri.removeprefix(PREFIX).replace("/", os.sep)
        return Resource.from_contents(json.loads(path.read_text(encoding="utf-8")))

    return Registry(retrieve=retrieve)


def _problems(path: str, text: str) -> list[str]:
    body = json.loads(text)
    uri = body["$schema"]
    schema = _registry().get_or_retrieve(uri).value.contents
    checker = validators.validator_for(schema)(schema, registry=_registry())
    return [
        f"{path}: {'/'.join(map(str, e.absolute_path)) or 'the file'}: {e.message[:200]}"
        for e in checker.iter_errors(body)
    ]


def validate(files: dict[str, str]) -> list[str]:
    """Every problem found: JSON files against their published schema, TMDL files for structure."""
    problems = []
    for path, text in files.items():
        if path.endswith((".json", ".pbir", ".pbism", ".pbip")):
            problems += _problems(path, text)
    model = {p: t for p, t in files.items() if p.endswith(".tmdl")}
    tables = {p.rsplit("/", 1)[-1][:-5] for p in model if "/tables/" in p}
    declared = {
        m.group(1).strip("'")
        for text in model.values()
        for m in re.finditer(r"^ref table (.+)$", text, re.MULTILINE)
    }
    if tables != declared:
        problems.append(
            f"model.tmdl lists tables {sorted(declared)} but the files are {sorted(tables)}"
        )
    for path, text in model.items():
        if "\t" not in text and path.endswith(("model.tmdl",)) and "model Model" not in text:
            problems.append(f"{path}: no model declaration")
        if text.count("\n\n\n"):
            problems.append(f"{path}: blank lines in a row")
    return problems


@lru_cache(maxsize=8)  # the main file and the linked tables
def _frame(path: str, modified: int):
    from backend.data.schema import typed_table

    return typed_table(Path(path))


def case_collisions(spec: Spec, frame: pd.DataFrame) -> list[str]:
    """Power BI compares text without regard to capital letters: 'North' and 'north' are one group,
    one filter value and one distinct value there, two in Studio. Say which used columns have that.
    """
    parts = {m.id: m for m in dax_map.used_measures(spec)}
    used = {
        d.field
        for d in spec.dimensions
        if not d.grain and any(t.dimension == d.id for t in spec.tiles)
    }
    used |= {f.field for f in pages.all_filters(spec) if f.kind == "category"}
    used |= {p.field for p in spec.pages if p.field}  # the column a detail or tooltip page shows
    used |= {m.field for m in parts.values() if m.op == "distinct_count" and m.field}
    kinds = {c.name: c.type for c in spec.dataset.columns}
    reasons = []
    for field in sorted(used):
        if kinds.get(field) != "categorical" or field not in frame:
            continue
        reasons.append(_clash(field, frame[field]))
    return [r for r in reasons if r]


def _fold(value) -> str:
    """Text as Power BI compares it: without regard to capitals or to spaces at the end (seen in Desktop
    2.161.851.0: 'Consumer ' and 'Consumer' are one group, and two such keys are one key)."""
    return str(value).casefold().rstrip(" ")


def _clash(label: str, values: pd.Series) -> str | None:
    """A sentence when `values` holds text that differs only by capitals or spaces at the end, else None."""
    seen: dict[str, set] = {}
    for value in values.dropna().unique():
        seen.setdefault(_fold(value), set()).add(str(value))
    clashes = sorted(sorted(v) for v in seen.values() if len(v) > 1)
    if not clashes:
        return None
    shown = "; ".join(" / ".join(f"'{x}'" for x in c) for c in clashes[:3])
    return (
        f"'{label}' has values that differ only by capital letters or spaces at the end ({shown}). Power BI "
        "treats them as one value, so its groups, filters and distinct counts would not match Studio's. "
        "Make the capitals and spacing consistent in the data first."
    )


def link_reasons(spec: Spec, main: pd.DataFrame, frames: dict[str, pd.DataFrame]) -> list[str]:
    """Why the linked tables in use cannot be exported, one sentence each: Power BI matches keys and groups
    text without regard to capitals, so a lookup field with values that differ only by capitals, a lookup
    key that does (it would not be unique there), or a main key that matches a lookup key only when capitals
    are ignored (Studio leaves that row Unknown, Power BI would join it) makes the numbers differ.
    """
    reasons = []
    used = set(used_lookup_fields(spec))
    for table in used_tables(spec):
        rows, link = frames[table.alias], relationship_of(spec, table)
        for field in sorted(f for f in used if lookup_field(spec, f)[0] is table):
            column = lookup_field(spec, field)[1]
            reasons.append(_clash(field, rows[column]))
        held = rows[link.column].dropna()
        twice = sorted({str(k) for k in held[held.duplicated()]})
        if twice:  # the data changed after the link was accepted; Power BI refuses such a model
            reasons.append(
                f"'{table.alias}' holds the key '{link.column}' more than once ({', '.join(repr(k) for k in twice[:3])}); "
                "a many-to-one link needs each key once. Check the link again on the data as it is now."
            )
        if next(c.type for c in table.columns if c.name == link.column) != "categorical":
            continue
        keys = rows[link.column].dropna().astype(str)
        reasons.append(_clash(f"{table.alias}.{link.column}", keys))
        exact, folded = set(keys), {_fold(k) for k in keys}
        asked = {str(k) for k in main[link.main_column].dropna().unique()}
        loose = sorted(k for k in asked - exact if _fold(k) in folded)
        if loose:
            reasons.append(
                f"'{link.main_column}' holds keys ({', '.join(repr(k) for k in loose[:3])}) that match a key of "
                f"'{table.alias}' only when capital letters are ignored (or spaces at the end). Studio leaves "
                "those rows Unknown; Power BI would link them. Make the capitals and spacing consistent in the "
                "data first."
            )
    return [r for r in reasons if r]


def preflight(spec: Spec, record: dict, lookups: dict[str, dict] | None = None) -> float:
    """Raise ExportRefused if the dashboard cannot be exported; else the size of the file's rows in MB
    (before they are written as Parquet). Writes nothing. `lookups` maps the alias of each linked table in
    use to its dataset's record: they need the same (local file, size limit) as the main file."""
    spec = pbir_charts.without_studio_only(
        spec
    )  # Power BI has no visual for these: skipped, not blocked
    try:
        dax_map.check(spec)
    except dax_map.Unmapped as why:
        raise ExportRefused(why.reasons) from None
    path = Path(record.get("path") or "")
    if path.suffix == ".s3" or not path.is_file():
        raise ExportRefused(
            [
                "The Power BI export needs the rows on this computer; this dataset is not a local file."
            ]
        )
    if path.stat().st_size > LIMIT_MB * 1024 * 1024:
        raise ExportRefused(
            [
                f"The file is {path.stat().st_size / 2**20:,.0f} MB, over the {LIMIT_MB} MB limit for a "
                "Power BI export (PRISM_STUDIO_POWERBI_MB)."
            ]
        )
    main = _frame(str(path), path.stat().st_mtime_ns)
    clashes = case_collisions(spec, main)
    frames, size = {}, path.stat().st_size
    for table in used_tables(spec):
        there = (lookups or {}).get(table.alias)
        where = Path((there or {}).get("path") or "")
        if there is None or where.suffix == ".s3" or not where.is_file():
            clashes.append(
                f"The linked table '{table.alias}' is not a file on this computer, so it cannot be exported."
            )
            continue
        size += where.stat().st_size
        frames[table.alias] = _frame(str(where), where.stat().st_mtime_ns)
    if size > LIMIT_MB * 1024 * 1024:
        raise ExportRefused(
            [
                f"The files come to {size / 2**20:,.0f} MB, over the {LIMIT_MB} MB limit for a "
                "Power BI export (PRISM_STUDIO_POWERBI_MB)."
            ]
        )
    # The model lists every column the dashboard was saved with; one the file has lost since cannot be written.
    for label, columns, frame in [
        ("the dataset", spec.dataset.columns, main),
        *((f"the linked table '{t.alias}'", t.columns, frames[t.alias]) for t in used_tables(spec) if t.alias in frames),
    ]:  # fmt: skip
        gone = [c.name for c in columns if c.name not in frame]
        if gone:
            clashes.append(
                f"Columns of {label} are gone from its data ({', '.join(repr(n) for n in gone[:5])}). Accept the "
                "data as it is now (the dashboard is marked Changed) before exporting."
            )
    for (
        tile
    ) in spec.tiles:  # a histogram needs values to bin, and names its columns after the field
        if tile.kind != "histogram" or tile.field not in main:
            continue
        taken = {c.name for c in spec.dataset.columns}
        for made in (
            pbir_charts.bin_label_column(tile.field),
            pbir_charts.bin_start_column(tile.field),
        ):
            if made in taken:
                clashes.append(
                    f"The dataset already has a column called '{made}', which the export needs for the "
                    f"histogram of '{tile.field}'. Rename that column first."
                )
        values = _numbers(main, tile.field)
        if not values.size:
            clashes.append(
                f"'{tile.field}' has no values to put in the histogram '{tile.title or tile.id}'."
            )
            continue
        cut = _bins(values)
        if len({label for *_, label in cut}) < len(
            cut
        ):  # Power BI groups by the label (seen in Desktop)
            clashes.append(
                f"The bins of the histogram '{tile.title or tile.id}' are too narrow for their names to tell "
                f"them apart ('{tile.field}' varies only past its 10th digit); Power BI would put bins with "
                "the same name into one bar."
            )
    if not clashes:
        clashes = link_reasons(spec, main, frames)
    if clashes:
        raise ExportRefused(clashes)
    return size / 2**20


def _numbers(frame: pd.DataFrame, field: str) -> pd.Series:
    """The column's values as the export writes them (numbers, the missing ones left out)."""
    return pd.to_numeric(frame[field], errors="coerce").astype("float64").dropna()


def histogram_bins(spec: Spec, frame: pd.DataFrame) -> dict[str, list[tuple[float, float, str]]]:
    """Each binned field's bins, (lower edge, upper edge, label): the width and start come once, from every
    exported row, by Studio's own rule (charts/histogram.py). Studio cuts them again from the rows that pass
    the filters; a Power BI filter cannot, so under one the bins keep this width."""
    out = {}
    for tile in spec.tiles:
        if tile.kind != "histogram" or tile.field in out:
            continue
        out[tile.field] = _bins(_numbers(frame, tile.field))
    return out


def _bins(values: pd.Series) -> list[tuple[float, float, str]]:
    edges = histogram.bin_edges(
        float(values.min()), float(values.max()), len(values), whole=not (values % 1 != 0).any()
    )
    return [(a, b, histogram.bin_label(a, b)) for a, b in zip(edges, edges[1:])]


def typed_parquet(frame: pd.DataFrame, columns: list) -> tuple[bytes, frozenset]:
    """`frame`'s `columns` typed for Power Query, as Parquet; and the numeric ones that hold only whole numbers."""
    out = pd.DataFrame(index=frame.index)
    whole = set()
    for c in columns:
        column = frame[c.name]
        if c.type == "categorical":
            out[c.name] = column.astype("string")
        elif c.type == "numeric":
            out[c.name] = pd.to_numeric(column, errors="coerce").astype("float64")
            if (out[c.name].dropna() % 1 == 0).all():
                whole.add(c.name)
        elif c.type == "datetime":
            out[c.name] = pd.to_datetime(column)
        else:
            out[c.name] = column.astype("boolean")
    buffer = io.BytesIO()
    pq.write_table(
        pa.Table.from_pandas(out, preserve_index=False),
        buffer,
        coerce_timestamps="ms",
        allow_truncated_timestamps=True,
    )
    return buffer.getvalue(), frozenset(whole)


def rows(
    spec: Spec, record: dict, lookups: dict[str, dict] | None = None
) -> tuple[bytes, frozenset]:
    """The rows Prism reads the file as, with the columns the dashboard knows, typed for Power Query,
    as Parquet; and the numeric columns that hold only whole numbers."""
    preflight(spec, record, lookups)
    path = Path(record["path"])
    return typed_parquet(_frame(str(path), path.stat().st_mtime_ns), spec.dataset.columns)


def lookup_rows(spec: Spec, lookups: dict[str, dict]) -> dict[str, bytes]:
    """The Parquet file of each linked table in use, by alias (typed the same way as the main file)."""
    found = {}
    for table in used_tables(spec):
        path = Path(lookups[table.alias]["path"])
        rows = _frame(str(path), path.stat().st_mtime_ns)
        key = relationship_of(spec, table).column
        # A row with no key is never matched (in Studio no key equals a missing one), and Power BI does not
        # load a model whose one side holds a blank key: it is left out.
        found[table.alias] = typed_parquet(rows[rows[key].notna()], table.columns)[0]
    return found


def _readme(title: str, spec: Spec, left_out: list[str] = ()) -> str:
    skipped = (
        "\nLeft out of this report\n" + "".join(f"- {line}\n" for line in left_out)
        if left_out
        else ""
    )
    return f"""{title}: a Power BI project made by Prism Studio

Open it
1. Unzip this folder anywhere. Keep the folders together.
2. Open {PINNED_DESKTOP}-or-later Power BI Desktop, then File > Open > the .pbip file.
   (Developer mode for Power BI projects must be on: Options > Preview features.)
3. Power BI asks for the parameter DataFolder: the full path of this folder's data folder, ending
   in a backslash, for example  C:\\Users\\you\\Downloads\\{title}\\data\\   (Power Query has no
   relative paths, so this one value is yours to give.)
4. Refresh. The data is the file Prism read, in data/data.parquet.

What is in it
- A 'data' table with the columns Prism detected, a measure for each number the dashboard shows,
  and a generated 'Date' table (year, quarter and month names as Prism writes them) joined to
  '{spec.main_date or 'no date'}'.
- A table for each linked lookup table the dashboard uses (data/<name>.parquet), joined to 'data' by a
  many-to-one relationship, and a calculated column on 'data' for each field of it that is grouped or
  filtered, which says Unknown where no lookup row matches (as Prism does).
- One page with a card for each total, bar, line and table visuals, and a slicer for each filter.
  Clicking a bar or a line filters the other visuals; the clicked one highlights.

Known limits
- A linked table's field is a column of 'data' worked out with RELATED, so it has to be refreshed with the
  data; a lookup that holds a key twice, or keys or values that differ only by capitals, blocks the export.
- A total over no rows shows blank here, 0 in Prism. A missing category is blank here, 'Unknown' in Prism.
- A histogram's bins are cut once, from every row in the export, by Prism's rule (Sturges' number of bins, a
  round width, bins starting at a multiple of it). Prism cuts them again from the rows that pass its filters;
  under a Power BI filter the bins here keep the whole data's width, so they differ from Prism's. With no filter
  they are the same. A bin with no rows is not drawn here (Prism draws it with a count of 0).
- A change over time (year on year, month on month, previous period, year to date) shown by date group compares
  groups of the rows the report's slicers select, as Prism does; the dates a slicer leaves out are not looked at.
  A card shows it over the slicer's range and looks back outside it.
- The grain switch and the filter values chosen in the browser are not carried over; the grain is the
  one saved in the dashboard.
- The export is blocked, with the reason, for a time zone other than UTC, a growth (change against the
  period before) shown by group, a date other than the main date, and a first-N-by-label list.
- Power BI compares text without regard to capitals; the export is blocked when a field has values that
  differ only by capitals, so groups and counts agree with Prism.
- Cards abbreviate large numbers (1.31M); the measure holds the exact value.
- Prism's checks (Verified, Query checked) do not travel: the numbers are Power BI's own.
- A waterfall shows the change of each group between its two periods; Power BI adds its own total bar
  (the net change) and not Studio's start and end bars. A funnel is sorted by value, so stages that do not
  narrow are in another order than in Studio. A treemap shows every group, with no 'Other'. A gauge's
  dial range is Power BI's own.
{skipped}
Written against Power BI Desktop {PINNED_DESKTOP} and the schemas in backend/studio/powerbi/schemas.
"""


def build(spec: Spec, record: dict, title: str, lookups: dict[str, dict] | None = None) -> bytes:
    """The zip file. Raises ExportRefused (cannot be exported) with the reasons. `lookups`: the records of the
    linked tables in use, by alias."""
    left_out = pbir_charts.skipped(spec)
    spec = pbir_charts.without_studio_only(spec)
    preflight(spec, record, lookups)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_")[:40] or "dashboard"
    files: dict[str, str] = {
        f"{safe}.pbip": json.dumps(
            {
                "$schema": PREFIX + "pbip/pbipProperties/1.0.0/schema.json",
                "version": "1.0",
                "artifacts": [{"report": {"path": f"{safe}.Report"}}],
                "settings": {"enableAutoRecovery": True},
            },
            indent=2,
        ),
        f"{safe}.Report/definition.pbir": json.dumps(
            {
                "$schema": PREFIX + "item/report/definitionProperties/2.0.0/schema.json",
                "version": PBIR_VERSION,
                "datasetReference": {"byPath": {"path": f"../{safe}.SemanticModel"}},
            },
            indent=2,
        ),
        f"{safe}.SemanticModel/definition.pbism": json.dumps(
            {
                "$schema": PREFIX + "item/semanticModel/definitionProperties/1.0.0/schema.json",
                "version": PBISM_VERSION,
            },
            indent=2,
        ),
    }
    data, integral = rows(spec, record, lookups)
    linked = lookup_rows(spec, lookups or {})
    path = Path(record["path"])
    bins = histogram_bins(spec, _frame(str(path), path.stat().st_mtime_ns))
    files |= {f"{safe}.SemanticModel/{p}": t for p, t in tmdl.files(spec, integral, bins).items()}
    files |= {f"{safe}.Report/{p}": t for p, t in pbir.files(spec, title).items()}
    problems = validate(files)
    if problems:
        raise ExportRefused(
            ["The Power BI files did not pass the schema check, so nothing was exported."]
            + problems[:5]
        )
    files["README.txt"] = _readme(safe, spec, left_out)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, text in files.items():
            z.writestr(path, text)
        z.writestr("data/data.parquet", data)
        for alias, content in linked.items():
            z.writestr(f"data/{alias}.parquet", content)
    return out.getvalue()
