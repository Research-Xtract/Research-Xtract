
"""Process Manager for ResearchXtract."""

import json
import multiprocessing

from researchxtract import config
from researchxtract.processes.indexer import run_indexer
from researchxtract.processes.query_handler import run_query_handler


def indexer_worker(corpus_path, index_path):
    """Run the indexer and report failure."""
    success = run_indexer(corpus_path, index_path)

    if not success:
        raise RuntimeError("Indexer process failed")


class ProcessManager:

    def __init__(self, index_path=None):
        self.context = multiprocessing.get_context("spawn")
        self.request_queue = self.context.Queue()
        self.response_queue = self.context.Queue()
        self.query_process = None

        self.index_path = str(index_path or config.INDEX_PATH)
        self.status_path = config.DATA_DIR / "index" / "process_status.json"

    def update_status(self, process_name, status):
        """Save process status to a JSON file."""
        self.status_path.parent.mkdir(parents=True, exist_ok=True)

        if self.status_path.exists():
            try:
                with open(self.status_path, "r", encoding="utf-8") as file:
                    statuses = json.load(file)
            except (json.JSONDecodeError, OSError):
                statuses = {}
        else:
            statuses = {}

        statuses[process_name] = status

        temporary_path = self.status_path.with_name(
            self.status_path.name + ".tmp"
        )

        with open(temporary_path, "w", encoding="utf-8") as file:
            json.dump(statuses, file, indent=4)
            file.flush()

        temporary_path.replace(self.status_path)

    def start_indexer(self, corpus_path=None):
        """Start the indexer using the selected corpus."""
        corpus_path = str(corpus_path or config.CORPUS_PATH)

        self.update_status("indexer", "running")

        process = self.context.Process(
            target=indexer_worker,
            args=(corpus_path, self.index_path)
        )

        process.start()
        process.join()

        if process.exitcode == 0:
            self.update_status("indexer", "completed")
            return True

        self.update_status("indexer", "failed")
        return False

    def start_query_handler(self):
        """Start the query handler process."""
        self.update_status("query_handler", "starting")

        self.query_process = self.context.Process(
            target=run_query_handler,
            args=(
                self.index_path,
                self.request_queue,
                self.response_queue
            )
        )

        self.query_process.start()
        self.update_status("query_handler", "running")

    def search(self, query, top_k=10):
        """Send a query and receive its result."""
        if self.query_process is None or not self.query_process.is_alive():
            self.update_status("query_handler", "failed")
            raise RuntimeError("Query Handler is not running")

        self.request_queue.put({
            "request_id": 1,
            "query": query,
            "top_k": top_k
        })

        return self.response_queue.get(timeout=10)

    def stop_query_handler(self):
        """Stop the query handler and record its status."""
        if self.query_process and self.query_process.is_alive():
            self.request_queue.put(None)
            self.query_process.join(timeout=5)

            if self.query_process.is_alive():
                self.query_process.terminate()
                self.query_process.join()

        self.update_status("query_handler", "stopped")

        self.request_queue.close()
        self.response_queue.close()
