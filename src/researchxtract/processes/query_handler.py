
"""Query Handler process for ResearchXtract."""

from researchxtract.core.search_engine import SearchEngine


def run_query_handler(index_path, request_queue, response_queue):
    """Load the saved index and handle search requests."""

    print("Query Handler process started")

    try:
        # Load the previously saved index
        engine = SearchEngine.load(index_path)

        while True:
            request = request_queue.get()

            # None indicates that the process should stop
            if request is None:
                break

            try:
                request_id = request["request_id"]
                query = request["query"]
                top_k = request.get("top_k", 10)

                result = engine.search(query, top_k)

                response_queue.put({
                    "request_id": request_id,
                    "result": result.to_dict(),
                    "error": None
                })

            except Exception as error:
                response_queue.put({
                    "request_id": request.get("request_id"),
                    "result": None,
                    "error": str(error)
                })

    except Exception as error:
        print(f"Query Handler failed: {error}")

    print("Query Handler process stopped")
