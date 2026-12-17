"""From the tiles of a dashboard to the fewest queries that answer them.

Tiles that group the same dimension under the same conditions share one query with a column per
measure; total tiles under the same conditions share one row; tiles that would send the same SQL
send it once. The merged result is cut back into what each tile would have received alone, in the
tile's own order, so a tile's numbers do not depend on which tiles sit beside it.
"""

from dataclasses import dataclass, field

from backend.studio import charts, semantics
from backend.studio.spec import TIME_OPS, Dimension, Spec, Tile
from backend.studio.state import Condition, DashboardState


@dataclass
class Job:
    sql: str
    tiles: list[Tile]
    kind: str = "single"  # single, kpis (one row for several totals) or groups (one row per group)
    measures: list[str] = field(default_factory=list)  # merged jobs: the columns, in order
    dimension: Dimension | None = None
    grain: str | None = None
    alone: list["Job"] = field(default_factory=list)  # what to run instead if a merge is cut short


def _singles(items: list[tuple[Tile, str]]) -> list[Job]:
    """One job per distinct SQL; tiles with the same SQL share it."""
    by_sql: dict[str, Job] = {}
    for tile, sql in items:
        by_sql.setdefault(sql, Job(sql, [])).tiles.append(tile)
    return list(by_sql.values())


def plan(
    spec: Spec, state: DashboardState, prepared: list[tuple[Tile, list[Condition], str]]
) -> list[Job]:
    """`prepared`: each tile with its conditions and the SQL it would send alone."""
    measures = {m.id: m for m in spec.measures}
    dimensions = {d.id: d for d in spec.dimensions}
    buckets: dict[tuple, list[tuple[Tile, list[Condition], str]]] = {}
    jobs: list[Job] = []
    for tile, conditions, sql in prepared:
        if charts.own_query(tile):  # its query is not one a bar or a table could share
            jobs.extend(_singles([(tile, sql)]))
            continue
        first = measures[tile.measure_ids[0]]
        if tile.kind == "kpi" and first.op not in TIME_OPS:
            key = ("kpis", tuple(conditions))
        elif tile.kind != "kpi" and dimensions[tile.dimension].top is None:
            dimension = dimensions[tile.dimension]
            key = ("groups", dimension.id, semantics.grain_of(dimension, state), tuple(conditions))
        else:
            jobs.extend(_singles([(tile, sql)]))
            continue
        buckets.setdefault(key, []).append((tile, conditions, sql))
    for key, members in buckets.items():
        alone = _singles([(t, sql) for t, _, sql in members])
        if len(alone) == 1:
            jobs.extend(alone)
            continue
        columns = list(dict.fromkeys(m for t, _, _ in members for m in t.measure_ids))
        conditions = members[0][1]
        if key[0] == "kpis":
            sql = semantics.kpis_sql(spec, columns, conditions)
            jobs.append(Job(sql, [t for t, _, _ in members], "kpis", columns, alone=alone))
            continue
        dimension, grain = dimensions[key[1]], key[2]
        sql = semantics.grouped_sql(
            spec,
            dimension,
            grain,
            [measures[m] for m in columns],
            conditions,
            "label ASC NULLS LAST",
        )
        jobs.append(
            Job(sql, [t for t, _, _ in members], "groups", columns, dimension, grain, alone)
        )
    return jobs


def _ordered(rows: list, sort: str) -> list:
    if sort == "label_asc":
        return sorted(rows, key=lambda r: r[0])
    if sort == "label_desc":
        return sorted(rows, key=lambda r: r[0], reverse=True)
    sign = -1 if sort == "value_desc" else 1
    return sorted(rows, key=lambda r: (r[1] is None, sign * (r[1] or 0), r[0]))


def split(job: Job, output: dict, spec: Spec) -> dict[str, dict] | None:
    """What each tile of the job would have received from its own query. None when a merged result
    was cut at the row limit, so that the tiles must be asked one by one."""
    if job.kind == "single":
        return {t.id: output for t in job.tiles}
    if job.kind == "kpis":
        row = output["rows"][0]
        out = {}
        for tile in job.tiles:
            n = job.measures.index(tile.measure_ids[0])
            out[tile.id] = {"rows": [[row[2 * n], row[2 * n + 1], row[-1]]], "row_count": 1}
        return out
    if output["row_count"] > len(output["rows"]):
        return None
    parts = {m.id: m for m in spec.measures}
    out = {}
    for tile in job.tiles:
        picks = [1 + job.measures.index(m) for m in tile.measure_ids]
        rows = [[row[0], *[row[i] for i in picks]] for row in output["rows"]]
        sort = semantics.sort_name(
            job.dimension, job.grain, semantics.has_value(parts[tile.measure_ids[0]])
        )
        out[tile.id] = {"rows": _ordered(rows, sort), "row_count": output["row_count"]}
    return out
