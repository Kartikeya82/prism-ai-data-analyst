# Prism's architecture

## Why a tool catalogue and not code generation

Most "chat with your data" tools ask a model to write Python and run it. That is flexible, but the
same question can get different code on different days, a wrong method looks as confident as a
right one, and running arbitrary code on someone's data needs a very good cage.

Prism gives the model a smaller job: choose one of about twenty tools and fill in its arguments,
usually column names. The tools are ordinary, tested functions listed in
`orchestration/tools/registry.py`. Questions with one fixed meaning ("show the correlation matrix")
do not reach a model at all; `orchestration/routing.py` sends them straight to the tool.

There is one exception. For totals, filters and rankings the model writes SQL. It must parse as a
single `SELECT`, and it runs in a separate process on an in-memory DuckDB with file and network
access switched off and that setting locked.

Statistical methods are chosen by code, never by the model. Correlation is Pearson only if both
columns pass a normality test, otherwise Spearman. For group comparisons,
`backend/analytics/stats/assumptions.py` checks normality and equal variances, and the result picks
between a t-test, Welch, Mann-Whitney, ANOVA or Kruskal-Wallis.

## How validation works

Every analysis tool's figures are worked out a second time by
`backend/analytics/validation/verifier.py`, using a different route: typically numpy computes and pandas or
scipy recompute. If they disagree, the answer says so and no summary is written.

A real example: when clustering was added, the tool reported scikit-learn's own inertia, and the
verifier recomputed it from the cluster assignments. On the retail data the two differed slightly,
because the library's figure belongs to the centres one step before the final ones. The check failed,
and the tool was changed.

Normality tests are derived a second time from their published formulas, and each row of a
clustering is checked to sit at its nearest centre. Simple SQL sums, averages and counts are
recounted with pandas; every other query is marked "Not recounted". A recount checks the figures, not
whether the query asks the right thing. For that, Prism refuses cause and what-if questions
by rule, and warns when a column you named is not in what ran.

## How method citations work

The citation is not written by the model. Code builds it from the tool's verified output: the method,
the rule that chose it, the sample size, the rows left out. So it cannot describe a test that did not
run.

The model's only part in the answer is the headline sentence, and only when no rule can write one. It
receives the question, the method, the column names and at most 20 rows, with long text cut. It is
told to use only numbers that appear there and to claim neither significance nor cause. The same
limits keep the context small: the schema is capped at 2,000 characters and history at three turns.

## Swapping model providers

All model calls go through `complete()` in `orchestration/llm/provider.py`. Providers are reached
with one SDK on OpenAI-compatible endpoints, so changing provider is two lines in `.env`. A model can
also be added in the app; it is tested with one small call before use. Tool selection and wording are
set separately, because some models can write text but cannot call tools.

## What was hardest, and what I would change

The hardest part was making checks that are independent enough to catch something without repeating
the same code twice, and saying plainly where they are not.

I would change four things. Sessions live in memory, so restarting the backend ends a conversation's
context. The sandbox limits memory only on Linux and macOS. Model training sits close enough to its
time limit that a slow laptop can hit it; it should run as a background job with progress. And the
verifier is one large file that should be split by tool family.

## Prism Studio

A dashboard is a Pydantic spec (tiles, measures, dimensions, filters). A semantic layer compiles it to
read-only SQL on one table; a planner merges tiles that share conditions into fewer queries, and a
runner executes them on the engine the strategy picks, with a result cache keyed by dataset version.
Each tile is checked (spec, query, then an independent pandas recount). Plain-English edits become
patches of at most 12 operations, produced by rules first and one model tool (`propose_patch`) only
when rules cannot read the request; a patch is shown and applied only on the user's yes. The HTML
export re-runs the dashboard for each filter value and embeds the results, so the file needs no server.

