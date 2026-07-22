from __future__ import annotations

import pytest

from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed


@pytest.mark.parametrize("transport", ["paid-api", "deepeval-judge", "remote-embedding"])
def test_all_network_transports_fail_before_use_in_offline_reproduction(
    transport: str,
) -> None:
    with pytest.raises(RuntimeError, match="prohibited"):
        assert_offline_transport_allowed(
            transport,
            environment={"FIREAGENT_OFFLINE_METHOD_REPRODUCTION": "1"},
        )
