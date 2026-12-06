# Phase 1: the three hardest decisions

## 1. Queries run on Prism's own reading of the file

The plan has DuckDB register the uploaded file. DuckDB reads files differently from Prism's type
detection: it drops the zeros in identifiers such as `007`, treats missing-value words differently,
and needs a downloaded extension for Excel. A query could then disagree with the schema shown to
the user and sent to the model.

So the file is read by the same code that detects the schema, each column is converted to its
detected type, and the result is copied into an in-memory DuckDB table called `data`. After that,
DuckDB's access to files and the network is switched off and the setting is locked.

Cost: the file is read again for every question. That takes a fraction of a second for the demo
file and will be slow near the 200 MB upload limit.

## 2. The model writes one sentence, and nothing else in the answer

Tool selection (Tier 2) produces a single SELECT statement. The explanation model (Tier 3) words the
finding from the question, the SQL and up to 20 result rows. The table comes straight from the
query, and the method citation and validation note are fixed text. If the finding model fails, the
result is still shown and the answer says why there is no summary.

The citation says "SQL GROUP BY query" only when the query has a GROUP BY.

Phase 1 validation is structural: one read-only query ran and returned rows. It does not check the
figures independently, and the interface says so.

## 3. Sandbox limits differ by operating system

| Limit | Linux, macOS | Windows |
|---|---|---|
| 60-second timeout | yes | yes |
| 2 GB memory (`resource` module) | yes | no |
| Network refused from Python | yes | yes |

The network block replaces Python's socket functions, so compiled code could bypass it; this is why
DuckDB's own external access is also off. A Windows job object could add a memory limit later.

The memory limit counts reserved address space, and DuckDB, OpenBLAS, Arrow and the C library
reserve it per thread or per processor core. They are therefore held to a few threads. Without
that, ordinary queries failed as "out of memory" on Linux with 20 cores while using about 200 MB.

## Other choices

- Uploads are kept in `.prism/` until deleted, and sessions live in memory.
- The backend refuses requests sent by other websites and answers only to `localhost` and
  `127.0.0.1`.
- Database connections are read-only and nothing about them is saved to disk. Questions run on
  uploaded files and on one SQLite table at a time (added at the user's request, 6 Dec 2026).
  The table is read again for each question; its path stays in memory until the backend stops.
  Binary columns are left out and named on screen. There is no size limit beyond the 60-second
  time limit (user's choices). PostgreSQL tables can only be browsed. Views can be asked about.
  For a database in WAL mode, SQLite may create its `-wal` and `-shm` side files.
- PostgreSQL tests run only when `PRISM_TEST_PG_DSN` is set.
