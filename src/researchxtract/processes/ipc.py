
"""Inter-Process Communication for ResearchXtract."""

import multiprocessing


def create_queues():
    """Create queues for communication between processes."""

    request_queue = multiprocessing.Queue()
    response_queue = multiprocessing.Queue()

    return request_queue, response_queue
