"""Register Model A (version 1) and Model B run 1 (version 2) under one name, then set aliases.
Each model is logged inside the MLflow run it came from, so the registry page links back to
that run's metrics. A goes first so it becomes version 1. Safe to run twice: a model whose
run already has a registered version is skipped.
"""
import mlflow
import mlflow.pyfunc
from mlflow import MlflowClient
from mlflow.models import ModelSignature
from mlflow.types import ColSpec, Schema

from ml.eval.metrics import LABELS
from ml.serving.labeler import LabelerModel

EXPERIMENT = "issuepilot-labeler"
REGISTERED_NAME = "issuepilot-labeler"


COMMON = ["mlflow==3.17.1", "numpy==2.5.4", "pandas==3.0.6"]
MODELS = [
    ("A", "model-a-kept-val", {"model": "artifacts/model_a.joblib"},
     COMMON + ["scikit-learn==1.9.1", "joblib==1.6.0"]),
    ("B", "model-b-seed42-val", {"checkpoint": "artifacts/run1_b16_len512/best"},
     COMMON + ["torch==2.11.0", "transformers==5.20.2"]),
]

SIGNATURE = ModelSignature(
    inputs=Schema([ColSpec("string", "title"), ColSpec("string", "body")]),
    outputs=Schema([ColSpec("double", label) for label in LABELS]),
)


def run_id_for(run_name):
    exp = mlflow.get_experiment_by_name(EXPERIMENT)
    found = mlflow.search_runs(experiment_ids=[exp.experiment_id],
                               filter_string=f"tags.mlflow.runName = '{run_name}'")
    assert len(found) == 1, f"expected exactly one run named {run_name}, found {len(found)}"
    return found.iloc[0]["run_id"]


def already_registered(client, run_id):          
    try:
        versions = client.search_model_versions(f"name='{REGISTERED_NAME}'")
    except Exception:
        return None
    return next((v for v in versions if v.run_id == run_id), None)


def register(client, kind, run_name, artifacts, pins):
    run_id = run_id_for(run_name)
    existing = already_registered(client, run_id)
    if existing is not None:
        print(f"{kind}: already registered as version {existing.version}, skipping")
        return existing.version

    with mlflow.start_run(run_id=run_id):         
        info = mlflow.pyfunc.log_model(
            name="labeler",
            python_model=LabelerModel(kind),
            artifacts=artifacts,
            signature=SIGNATURE,
            code_paths=["ml"],                   
            pip_requirements=pins,
        )
    version = mlflow.register_model(info.model_uri, REGISTERED_NAME)
    client.set_model_version_tag(REGISTERED_NAME, version.version, "model_kind", kind)
    client.set_model_version_tag(REGISTERED_NAME, version.version, "source_run", run_name)
    print(f"{kind}: registered as version {version.version}")
    return version.version


def main():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment(EXPERIMENT)
    client = MlflowClient()

    versions = {kind: register(client, kind, run_name, artifacts, pins)
                for kind, run_name, artifacts, pins in MODELS}

    client.set_registered_model_alias(REGISTERED_NAME, "baseline", versions["A"])
    client.set_registered_model_alias(REGISTERED_NAME, "champion", versions["A"])
    client.set_registered_model_alias(REGISTERED_NAME, "challenger", versions["B"])
    for alias in ("baseline", "champion", "challenger"):
        v = client.get_model_version_by_alias(REGISTERED_NAME, alias)
        print(f"alias {alias} -> version {v.version} (kind {v.tags.get('model_kind')})")


if __name__ == "__main__":
    main()