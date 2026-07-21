from __future__ import annotations

import pytest

from fire_agent_demo.runtime.assurance.storage import connect_assurance_database


@pytest.fixture
def assurance_db(tmp_path):
    connection = connect_assurance_database(tmp_path / "assurance.sqlite")
    try:
        yield connection
    finally:
        connection.close()
