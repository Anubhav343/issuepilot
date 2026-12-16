"""Wraps the two models triage needs, each loaded once at worker start: Embedder (title, body to unit vector) and Labeler (title, body to label probabilities).
Both follow the training recipes exactly (template stripped, normalized vectors, LABELS order), so a new issue is comparable with the stored ones.
"""

import pandas as pd

from ml.data.text import embedding_text
from ml.eval.metrics import LABELS
from services.common.db.load_embeddings import model_label

EMBEDDING_MODEL_ID = "BAAI/bge-small-en-v1.5"
EMBEDDING_MODEL_LABEL = model_label({"model_id": EMBEDDING_MODEL_ID, "strip_template": True})
LABELER_NAME = "issuepilot-labeler"
LABELER_ALIAS = "champion"


class Embedder:
    label = EMBEDDING_MODEL_LABEL

    def __init__(self, model):
        self._model = model 

    @classmethod
    def load(cls):
        from sentence_transformers import SentenceTransformer  

        return cls(SentenceTransformer(EMBEDDING_MODEL_ID))

    def embed(self, title, body):
        text = embedding_text(title or "", body or "", strip_template=True) 
        vector = self._model.encode([text], normalize_embeddings=True, convert_to_numpy=True)[0]
        return [float(x) for x in vector]


class Labeler:
    name = LABELER_NAME

    def __init__(self, model, version):
        self._model = model  
        self.version = str(version)

    @classmethod
    def load(cls, tracking_uri, alias=LABELER_ALIAS):
        import mlflow
        import mlflow.pyfunc

        mlflow.set_tracking_uri(tracking_uri)
        model = mlflow.pyfunc.load_model(f"models:/{LABELER_NAME}@{alias}")
        version = mlflow.MlflowClient().get_model_version_by_alias(LABELER_NAME, alias).version  
        return cls(model, version)

    def predict(self, title, body):
        frame = pd.DataFrame({"title": [title or ""], "body": [body or ""]})
        row = self._model.predict(frame).iloc[0]
        return {label: float(row[label]) for label in LABELS}
