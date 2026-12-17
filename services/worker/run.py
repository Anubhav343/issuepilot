"""Entry point for the queue worker, started with python -m services.worker.run.
Loads the triage models once (from baked folders when LABELER_MODEL_DIR is set, else the registry), builds the GitHub client, Redis queue and database session factory from the environment, then loops until stopped.
"""

import logging

from services.common.config import embedder_model_dir, labeler_model_dir, mlflow_tracking_uri, redis_url
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.github.client import GitHubApp
from services.queue.jobs import JobQueue
from services.triage.handler import TriageHandler
from services.triage.models import Embedder, Labeler
from services.worker.worker import Worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger(__name__)
    log.info("loading models")
    embedder = Embedder.load(embedder_model_dir())
    model_dir = labeler_model_dir()
    labeler = Labeler.from_directory(model_dir) if model_dir else Labeler.load(mlflow_tracking_uri())
    log.info("models ready: %s, %s version %s", embedder.label, labeler.name, labeler.version)

    github = GitHubApp.from_env()  # fails here if the GitHub settings are missing, not on the first live event
    queue = JobQueue.from_url(redis_url(), socket_timeout=15.0)
    worker = Worker(queue, make_session_factory(make_engine()), handler=TriageHandler(embedder, labeler, github))
    worker.start()
    try:
        worker.run_forever(lambda: False)
    except KeyboardInterrupt:
        log.info("worker stopped")


if __name__ == "__main__":
    main()
