import pytest
from fire_agent_demo.control_planes.resource_admin.services.impact_service import ImpactService


def test_impact_traverses_explicit_lineage(mini_control_plane):
    result = ImpactService(mini_control_plane["database"]).inspect("CHK_1", 2)
    assert "RULE_1" in result["related_rules"]
    assert "TRIPLE_1" in result["related_triples"]
    assert result["recommendation_only"] is True


def test_unknown_impact_asset_fails(mini_control_plane):
    with pytest.raises(KeyError): ImpactService(mini_control_plane["database"]).inspect("UNKNOWN")
