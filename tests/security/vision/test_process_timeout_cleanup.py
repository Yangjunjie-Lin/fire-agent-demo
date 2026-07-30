from __future__ import annotations

import time

import pytest

from fire_agent_demo.runtime.stages.context.vision.errors import VisionTimeoutError
from fire_agent_demo.runtime.stages.context.vision.process_isolation import IsolatedProcessClient


def _sleep_worker(connection, _payload):
    connection.send({"type": "ready"})
    message = connection.recv()
    if message.get("op") == "sleep":
        time.sleep(10)


def test_timeout_terminates_worker_and_releases_process() -> None:
    client = IsolatedProcessClient(target=_sleep_worker, init_payload={})
    client.start(2.0)
    pid = client.pid
    with pytest.raises(VisionTimeoutError):
        client.request({"op": "sleep"}, timeout_seconds=0.01)
    assert pid is not None
    assert client.is_alive is False
    client.close()
