from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database


def test_database_schema_and_pragmas(mini_control_plane):
    connection = connect_database(mini_control_plane["database"])
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"assets","relations","reviews","bundles","bundle_members","quality_issues","experiments","index_builds"} <= tables
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
