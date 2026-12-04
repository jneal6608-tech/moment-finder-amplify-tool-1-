from pathlib import Path

import pytest

from src.fixtures import Fixtures
from src.transcript import fetch_video

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def ted_talk():
    """A real recorded transcript (replay only: never touches the network)."""
    return fetch_video("iG9CE55wbtY", None, None, Fixtures(FIX, "replay"))
