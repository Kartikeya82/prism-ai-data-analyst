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
3. **More than one storage kind.** Where a company's data lives: S3 with its own endpoint and keys per
   connection (only one set is supported today), Azure storage, Google Cloud Storage, HDFS (Hadoop on
   their own servers), and table formats such as Delta and Iceberg, where the data is a named table and
   not a file path. Each needs its own connection settings. Done when: each kind has one passing query on
   a real cluster.
4. **More than SQL.** Prism's other tools (correlations, tests, regression, classifiers, clustering,
   forecasts, cleaning, the report) do not run on a cluster. First step, cheap: run the heavy SQL on the
   cluster, bring back a sample or summary table, and run Prism's own analysis on that locally, as is
   already done for model training. Later and harder: run the analysis on the cluster (MLlib did not work
   through Spark Connect on the demo cluster). Done when: a question that needs a test or a chart works on
   a cluster table and says it used a sample.
5. **A test run on a real cluster**, with times written down next to the one-machine figures.

### Getting a cluster to test against (research, 10 Dec 2026; searched, not tried)

- Google Cloud's managed Spark service: its serverless runtime supports Spark Connect and has a client
  package. <https://docs.cloud.google.com/managed-spark/docs/guides/spark-connect-client?hl=en>
- AWS EMR Serverless: Spark Connect from release 7.13 (announced 9 June 2026).
  <https://aws.amazon.com/about-aws/whats-new/2026/05/amazon-emr-serverless-spark-connect>
- Databricks Free Edition: free but serverless only, with daily quotas and for non-commercial use.
  <https://docs.databricks.com/aws/en/getting-started/free-edition> Whether it accepts plain Spark Connect
  from outside is not confirmed; check before choosing it.
- Free credits and prices for the Google and AWS services were not found; look them up before signing up.
- Or Spark 4 in standalone mode on a few computers on one network (free, more setup).

### The "data stays local" rule

An enterprise's data is on its own servers or cloud, so "stays local" cannot hold for that audience.
Proposed wording, for the user to decide: **data never leaves the customer's own environment**, with Prism
installed inside it and run by the customer. A hosted service run by us would break it. Unchanged either
way: read-only database connections, rule-based statistics, every number checked and every method shown,
no model-written code, no keys committed. The one place data still leaves is the model provider (column
names and up to 20 rows per question), which is why item 3 of section 2 matters.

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

## Out of scope (decided 17 Dec 2026, user's yes)

Power BI features Prism will not build, with the reason for each.

1. **Cloud and app connectors** (Salesforce, SharePoint, web), DirectQuery against hosted sources,
   on-premises gateways, Direct Lake. Gateways and Direct Lake only bridge Microsoft's cloud to the data
   and mean nothing for a local-first app. DirectQuery's useful part already exists: Prism asks live,
   read-only questions of SQLite and PostgreSQL, and Spark handles files too big for memory. Cloud
   connectors would send data out or pull it in, against "data stays local", and bring accounts and
   credentials; exporting a CSV and opening it does the same job. Kept for later instead (not approved):
   more databases (MySQL, SQL Server).
2. **AI agents that edit the model through Microsoft's MCP server.** Prism already has its own edit path
   (plain English, read what it would do, approve). A second path able to edit without that approval would
   undercut the checking and approval Prism is built on. A possible future idea, not parity and not
   planned: exposing Prism's own checked analysis tools through an MCP server for other AI tools.
3. **Comments, the PowerPoint add-in, Teams and SharePoint embedding.** They assume several people,
   accounts and a hosted service; Prism is single-user and local until a hosted version is approved.
   Substitutes: the one-file HTML export can be shared, and PDF and image export stays a later item.
   Comments only make sense after hosting.
