from dataclasses import replace

import pytest

from fire_agent_demo.control_planes.resource_admin.config import validate_config_contract


def test_unsupported_nondeterministic_and_external_html_modes_fail_closed(mini_control_plane):
    config = mini_control_plane["config"]
    with pytest.raises(ValueError, match="deterministic_ordering=true"):
        validate_config_contract(replace(config, index=replace(config.index, deterministic_ordering=False)))
    with pytest.raises(ValueError, match="self_contained_html=true"):
        validate_config_contract(replace(config, visualization=replace(config.visualization, self_contained_html=False)))


@pytest.mark.parametrize("field", ["allow_processed_asset_write", "allow_formal_bundle_overwrite", "allow_automatic_approval", "allow_automatic_rebuild", "real_world_execution_allowed", "allow_runtime_asset_mutation"])
def test_unsupported_safety_flags_fail_closed(mini_control_plane, field):
    config = mini_control_plane["config"]
    with pytest.raises(ValueError, match=field):
        validate_config_contract(replace(config, safety=replace(config.safety, **{field: True})))
