"""Prints the logged test metrics of Model A and Model B side by side from the MLflow database.
Read-only: it queries mlflow.db and changes nothing.
"""

import mlflow

mlflow.set_tracking_uri("sqlite:///mlflow.db")
runs = mlflow.search_runs(experiment_names=["issuepilot-labeler"])
runs = runs[runs["tags.mlflow.runName"].isin(["model-a-kept-test", "model-b-seed42-test"])]
cols = ["tags.mlflow.runName"] + [c for c in runs.columns if c.startswith("metrics.")]
print(runs[cols].set_index("tags.mlflow.runName").T.round(3).to_string())
