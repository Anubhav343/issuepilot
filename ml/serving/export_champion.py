"""Exports the registry's champion model into a plain folder: the MLflow model files plus registry.json naming its version.
Refuses to replace a folder this script did not make, and prints the folder size so growth of the repository stays visible.
"""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

import mlflow
import mlflow.artifacts
from mlflow import MlflowClient

NAME = "issuepilot-labeler"
ALIAS = "champion"
TRACKING_URI = "sqlite:///mlflow.db"
DEFAULT_OUT = Path("models/labeler")
RECORD = "registry.json"


def folder_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def check_target(out: Path) -> None:
    if out.exists() and any(out.iterdir()) and not (out / RECORD).exists():
        raise RuntimeError(f"Refusing to replace {out}: it was not made by this script")


def model_root(download_dir: Path) -> Path:
    found = next(download_dir.rglob("MLmodel"), None)
    if found is None:
        raise RuntimeError(f"No MLmodel file found under {download_dir}")
    return found.parent


def export_champion(out: Path = DEFAULT_OUT, alias: str = ALIAS, tracking_uri: str = TRACKING_URI) -> dict:
    check_target(out)
    mlflow.set_tracking_uri(tracking_uri)
    version = str(MlflowClient().get_model_version_by_alias(NAME, alias).version)  
    with tempfile.TemporaryDirectory() as tmp:
        mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{NAME}/{version}", dst_path=tmp)
        if out.exists():
            shutil.rmtree(out) 
        shutil.copytree(model_root(Path(tmp)), out)
    record = {"name": NAME, "alias": alias, "version": version}
    (out / RECORD).write_text(json.dumps(record, indent=2) + "\n")
    return record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--alias", default=ALIAS)
    args = parser.parse_args()

    record = export_champion(args.out, args.alias)
    megabytes = folder_size(args.out) / 1_000_000
    print(f"exported {record['name']} version {record['version']} (alias {record['alias']}) to {args.out}, {megabytes:.1f} MB")


if __name__ == "__main__":
    main()
