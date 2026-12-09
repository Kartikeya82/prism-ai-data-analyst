# Future work

Proposed, not approved, not built. Each item needs the user's yes before work starts (CLAUDE.md approval
rules). Written 10 Dec 2026, after the 15 GB benchmark in `docs/v4-amendments.md`.

## Where Prism stands

- One person, one computer. DuckDB answers SQL on files of any size (15 GB in 16 s); local Spark works but
  is slower on one machine, so it is used only when asked for, for classifiers, and for the S3 store.
- A Docker Spark cluster (`docker compose --profile spark`) is a demo on one computer. It runs SQL on
  Parquet in an S3-compatible store and is tested only there. It adds no capacity.

## 1. Real-cluster support

Why: Prism's value on a cluster is that a non-expert asks in plain English, the cluster does the heavy
work, and the answer comes back with its method and checks. The data stays where it is.

Needs a real cluster to test against (none is available today), so it is blocked until one is.

1. **Connect with a login.** A connection card (like the database one) takes a Spark Connect address and a
   token, with TLS. Secrets are never saved. Done when: a query runs on a token-protected cluster and a
   wrong token gives a plain error.
2. **Browse the cluster's tables.** List catalogs, schemas and tables (Hive, Delta, Unity Catalog) and
   open one without typing paths; read the schema from the catalog, not by opening files. Done when: a
   table is opened from the list and a question about it is answered.
3. **More than one storage kind.** S3 with its own endpoint and keys per connection, plus HDFS, Azure and
   Google storage if a cluster needs them. Done when: each kind has one passing query on a real cluster.
4. **More than SQL.** Charts and checks on cluster results (rows are capped at 1,000), then distributed
   model training if MLlib can run through Spark Connect (it could not on the demo cluster).
5. **A test run on a real cluster**, with times written down next to the one-machine figures.

Open question: the user's rule "data stays local" (CLAUDE.md) means a cluster in another place is a change
to that rule and needs a decision first. Also check whether Databricks, which has its own connection
library, can be reached by plain Spark Connect before promising it.

## 2. A version a company can run (Stage 4 of Plan v4)

Not viable for an enterprise today: no accounts or roles, no audit trail, sessions kept in memory, one
machine, and each question sends column names and up to 20 result rows to an outside model provider.

1. **Accounts and roles**, and per-user data. Done when: two users on one server cannot see each other's
   files or chats.
2. **Audit log** of who asked what and which data it touched.
3. **A private model option** (self-hosted or in the company's own cloud) so no data goes to a public
   provider; the model call stays behind `complete()`.
4. **Shared storage for sessions and chats** (a database several servers use), so a restart or a second
   server does not lose open conversations.
5. **A security review** of file-path registration, uploads and the SQL sandbox for a multi-user setting.

Stage 4's hosted app would hold other people's data, which breaks "data stays local" and needs the user's
decision first (already noted in CLAUDE.md).

## 3. Smaller items left over

- Speed: start the Spark session in the background when a Parquet file is opened; a benchmark script and
  table for the README (Plan v4, Stage 3).
- The walkthrough video (`brag-output/`) predates the v3 and v4 work and needs re-recording (Stage 5).
- Date-time columns on the on-disk DuckDB path have only the equivalence tests that exist for Spark; add
  a Parquet file with dates and nulls to them.
