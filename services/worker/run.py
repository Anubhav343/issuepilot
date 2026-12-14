"""Entry point for the queue worker, started with python -m services.worker.run.
Builds the Redis queue and the database session factory from the environment, then loops until Ctrl+C.
"""

import logging

from services.common.config import redis_url
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.queue.jobs import JobQueue
from services.worker.worker import Worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    queue = JobQueue.from_url(redis_url(), socket_timeout=15.0) 
    worker = Worker(queue, make_session_factory(make_engine()))
    worker.start()
    try:
        worker.run_forever(lambda: False)
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("worker stopped")


if __name__ == "__main__":
    main()


