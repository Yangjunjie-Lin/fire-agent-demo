from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import EpisodeStatus, PCFContractError, ReleaseEpisode

from .conftest import T0


def test_release_episode_round_trip_and_closed_timestamp():
    episode = ReleaseEpisode(
        "EPISODE", None, EpisodeStatus.CLOSED, "COMPLETE", T0,
        "2026-01-02T04:04:05+00:00",
    )
    assert ReleaseEpisode.from_dict(episode.to_dict()) == episode


def test_release_episode_requires_consistent_status_and_timezone(history):
    with pytest.raises(PCFContractError):
        replace(history.current_release_episode, episode_status=EpisodeStatus.CLOSED)
    with pytest.raises(PCFContractError, match="timezone"):
        replace(history.current_release_episode, started_at="2026-01-02T03:04:05")
