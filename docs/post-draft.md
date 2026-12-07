I built Prism, a data analyst you can check.

Ask a question about a file in plain English and you get the answer, the method and why it was
chosen, the code, and whether a second implementation got the same figures.

The design decision I care most about: the model does not write analysis code. It picks from a fixed
set of tested tools, and the statistics are chosen by rules. (For simple totals and filters it writes
one read-only SQL query, which is checked before it runs.)

What is inside: exploratory reports, data cleaning with approval, hypothesis tests, model comparison
with SHAP, clustering, MLflow tracking, and a Kafka to Spark to Delta stream. Your files stay on your
machine.

Built with React, FastAPI, LangGraph, DuckDB and scikit-learn.

My favourite moment: the independent check caught a real mismatch in my own clustering code.
