"""The semantic model as TMDL text files: the data table (typed columns, measures with formats, a
Power Query step that reads the Parquet file), the generated Date table, and the one relationship.

A histogram adds two calculated columns to the data table (its bins, cut at export time: package.histogram_bins).

Linked tables (Week 15): each lookup table the dashboard uses is a table of its own, read from its own Parquet
file, with a many-to-one relationship from the main table's key column to the lookup's key (single direction:
the lookup filters the main table). The main table gets one calculated column for each lookup field that a
group or filter uses, named like the Studio field (`customers.segment`), worked out as
COALESCE(RELATED(lookup[column]), "Unknown"): a main row with no matching lookup row shows as Unknown, as it
does in Studio, instead of as Power BI's blank. Visuals and slicers bind to those columns, so the groups,
filters and totals are the same as Studio's.

Lineage tags are derived from names, so the same dashboard exports the same files.
"""

import re
import uuid

from backend.studio.powerbi import dax_map
from backend.studio.spec import (
    Spec,
    TableRef,
    lookup_field,
    relationship_of,
    used_lookup_fields,
    used_tables,
)

DATA_FILE = "data.parquet"
TYPES = {
    "numeric": ("double", "number"),
    "categorical": ("string", "text"),
    "datetime": ("dateTime", "datetime"),
    "boolean": ("boolean", "logical"),
}
_PLAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def name(text: str) -> str:
    """A TMDL object name: bare if it is a plain word, else in single quotes."""
    return text if _PLAIN.fullmatch(text) else "'" + text.replace("'", "''") + "'"


def tag(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "prism-studio/" + "/".join(parts)))


def _m_text(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def data_table(spec: Spec, integral: frozenset = frozenset(), bins: dict | None = None) -> str:
    day = dax_map.day_column(spec) if spec.main_date and dax_map.needs_date_table(spec) else None
    lines = [f"table {name(dax_map.TABLE)}", f"\tlineageTag: {tag('table', dax_map.TABLE)}", ""]
    parts = {m.id: m for m in spec.measures}
    for measure in dax_map.used_measures(spec):
        label = dax_map.measure_names(spec)[measure.id]
        lines += [
            f"\tmeasure {name(label)} = {dax_map.dax(spec, measure)}",
            f"\t\tformatString: {dax_map.format_string(measure, integral, parts.get(measure.of))}",
            f"\t\tlineageTag: {tag('measure', measure.id)}",
            "",
        ]
    for label, expression, format_string, tile_id in dax_map.tile_measures(spec):
        lines += [
            f"\tmeasure {name(label)} = {expression}",
            f"\t\tformatString: {format_string}",
            f"\t\tlineageTag: {tag('measure', tile_id, label)}",
            "",
        ]
    for c in spec.dataset.columns:
        lines += [
            f"\tcolumn {name(c.name)}",
            f"\t\tdataType: {TYPES[c.type][0]}",
            f"\t\tlineageTag: {tag('column', c.name)}",
            "\t\tsummarizeBy: none",
            f"\t\tsourceColumn: {c.name}",
            "",
        ]
    for field in used_lookup_fields(spec):  # a linked table's column, with Unknown for no match
        table, column = lookup_field(spec, field)
        lines += [
            f'\tcolumn {name(field)} = COALESCE(RELATED({dax_map.column(table.alias, column)}), "Unknown")',
            "\t\tdataType: string",
            f"\t\tlineageTag: {tag('column', field)}",
            "\t\tsummarizeBy: none",
            "",
        ]
    for field, cut in (bins or {}).items():  # a histogram's bins, cut once at export time
        for label, expression, kind, sort_by in dax_map.bin_columns(field, cut):
            lines += [
                f"\tcolumn {name(label)} = {expression}",
                f"\t\tdataType: {kind}",
                *([f"\t\tsortByColumn: {name(sort_by)}"] if sort_by else []),
                f"\t\tlineageTag: {tag('column', label)}",
                "\t\tsummarizeBy: none",
                "",
            ]
    if day:
        lines += [
            f"\tcolumn {name(day)}",
            "\t\tdataType: dateTime",
            "\t\tformatString: Short Date",
            "\t\tisHidden",
            f"\t\tlineageTag: {tag('column', day)}",
            "\t\tsummarizeBy: none",
            f"\t\tsourceColumn: {day}",
            "",
        ]
    steps = [f"Source = Parquet.Document(File.Contents(DataFolder & {_m_text(DATA_FILE)}))"]
    types = ", ".join(
        f"{{{_m_text(c.name)}, type {TYPES[c.type][1]}}}" for c in spec.dataset.columns
    )
    steps.append(f"Typed = Table.TransformColumnTypes(Source, {{{types}}})")
    last = "Typed"
    if day:
        steps.append(
            f"WithDay = Table.AddColumn(Typed, {_m_text(day)}, "
            f"each Date.From(Record.Field(_, {_m_text(spec.main_date)})), type date)"
        )
        last = "WithDay"
    body = ",\n".join("\t\t\t\t\t" + s for s in steps)
    lines += [
        f"\tpartition {name(dax_map.TABLE)} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        body,
        "\t\t\t\tin",
        f"\t\t\t\t\t{last}",
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(lines)


def lookup_table(table: TableRef) -> str:
    """A linked table: typed columns and a Power Query step that reads its own Parquet file."""
    lines = [f"table {name(table.alias)}", f"\tlineageTag: {tag('table', table.alias)}", ""]
    for c in table.columns:
        lines += [
            f"\tcolumn {name(c.name)}",
            f"\t\tdataType: {TYPES[c.type][0]}",
            f"\t\tlineageTag: {tag('column', table.alias, c.name)}",
            "\t\tsummarizeBy: none",
            f"\t\tsourceColumn: {c.name}",
            "",
        ]
    types = ", ".join(f"{{{_m_text(c.name)}, type {TYPES[c.type][1]}}}" for c in table.columns)
    steps = [
        f"Source = Parquet.Document(File.Contents(DataFolder & {_m_text(table.alias + '.parquet')}))",
        f"Typed = Table.TransformColumnTypes(Source, {{{types}}})",
    ]
    body = ",\n".join("\t\t\t\t\t" + s for s in steps)
    lines += [
        f"\tpartition {name(table.alias)} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        body,
        "\t\t\t\tin",
        "\t\t\t\t\tTyped",
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(lines)


def date_table(spec: Spec) -> str:
    day = dax_map.column(dax_map.TABLE, dax_map.day_column(spec))
    year = 'FORMAT(YEAR([Date]), "0000")'
    columns = [
        ("Year", year),
        ("Quarter", f'{year} & "-Q" & FORMAT(QUARTER([Date]), "0")'),
        ("Month", f'{year} & "-" & FORMAT(MONTH([Date]), "00")'),
    ]
    lines = [
        f"table {dax_map.DATE_TABLE}",
        f"\tlineageTag: {tag('table', dax_map.DATE_TABLE)}",
        "\tdataCategory: Time",
        "",
        "\tcolumn Date",
        "\t\tdataType: dateTime",
        "\t\tisKey",
        "\t\tformatString: Short Date",
        f"\t\tlineageTag: {tag('column', 'Date')}",
        "\t\tsummarizeBy: none",
        "\t\tsourceColumn: [Date]",
        "",
    ]
    for label, expression in columns:
        lines += [
            f"\tcolumn {label} = {expression}",
            "\t\tdataType: string",
            f"\t\tlineageTag: {tag('column', label)}",
            "\t\tsummarizeBy: none",
            "",
        ]
    lines += [
        f"\tpartition {dax_map.DATE_TABLE} = calculated",
        "\t\tmode: import",
        f"\t\tsource = CALENDAR(DATE(YEAR(MIN({day})), 1, 1), DATE(YEAR(MAX({day})), 12, 31))",
        "",
    ]
    return "\n".join(lines)


def expressions() -> str:
    """The DataFolder parameter: the folder that holds data.parquet. Power Query has no relative paths."""
    return "\n".join(
        [
            'expression DataFolder = "" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
            f"\tlineageTag: {tag('expression', 'DataFolder')}",
            "",
        ]
    )


def relationships(spec: Spec) -> str:
    """The date relationship (when there is a Date table), then one for each linked table in use: from the main
    table's key (the many side) to the lookup's key (the one side). Power BI's default for a relationship is
    many-to-one with the one side filtering the many side, so nothing more is said."""
    parts = []
    if dax_map.needs_date_table(spec):
        parts += [
            f"relationship {tag('relationship', 'date')}",
            f"\tfromColumn: {name(dax_map.TABLE)}.{name(dax_map.day_column(spec))}",
            f"\ttoColumn: {dax_map.DATE_TABLE}.Date",
            "",
        ]
    for table in used_tables(spec):
        link = relationship_of(spec, table)
        parts += [
            f"relationship {tag('relationship', table.alias)}",
            f"\tfromColumn: {name(dax_map.TABLE)}.{name(link.main_column)}",
            f"\ttoColumn: {name(table.alias)}.{name(link.column)}",
            "",
        ]
    return "\n".join(parts)


def model(spec: Spec) -> str:
    tables = [dax_map.TABLE] + ([dax_map.DATE_TABLE] if dax_map.needs_date_table(spec) else [])
    tables += [name(t.alias) for t in used_tables(spec)]
    lines = [
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures",
        "",
        *[f"ref table {t}" for t in tables],
        "ref expression DataFolder",
        "",
    ]
    return "\n".join(lines)


def files(
    spec: Spec, integral: frozenset = frozenset(), bins: dict | None = None
) -> dict[str, str]:
    """Path (inside the SemanticModel folder) -> TMDL text."""
    out = {
        "definition/database.tmdl": "database\n\tcompatibilityLevel: 1601\n",
        "definition/model.tmdl": model(spec),
        "definition/expressions.tmdl": expressions(),
        f"definition/tables/{dax_map.TABLE}.tmdl": data_table(spec, integral, bins),
    }
    if dax_map.needs_date_table(spec):
        out[f"definition/tables/{dax_map.DATE_TABLE}.tmdl"] = date_table(spec)
    for table in used_tables(spec):
        out[f"definition/tables/{table.alias}.tmdl"] = lookup_table(table)
    if dax_map.needs_date_table(spec) or used_tables(spec):
        out["definition/relationships.tmdl"] = relationships(spec)
    return out
