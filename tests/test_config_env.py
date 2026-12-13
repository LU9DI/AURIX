import os
from unittest.mock import patch
from aurix.config import get_env_int, get_max_steps

def test_invalid_max_steps_falls_back_to_default():
    for raw in ("abc", "6.0", "", "1_0x"):
        with patch.dict(os.environ, {"AURIX_MAX_STEPS": raw}):
            assert get_max_steps() == 6

def test_max_steps_still_clamped():
    with patch.dict(os.environ, {"AURIX_MAX_STEPS": "999"}):
        assert get_max_steps() == 20
    with patch.dict(os.environ, {"AURIX_MAX_STEPS": "-3"}):
        assert get_max_steps() == 1

def test_research_env_int_invalid_and_clamped():
    with patch.dict(os.environ, {"AURIX_RESEARCH_MAX_RESULTS": "abc"}):
        assert get_env_int("AURIX_RESEARCH_MAX_RESULTS", 3, 1, 50) == 3
    with patch.dict(os.environ, {"AURIX_RESEARCH_MAX_RESULTS": "-9"}):
        assert get_env_int("AURIX_RESEARCH_MAX_RESULTS", 3, 1, 50) == 1
    with patch.dict(os.environ, {"AURIX_RESEARCH_MAX_RESULTS": "999"}):
        assert get_env_int("AURIX_RESEARCH_MAX_RESULTS", 3, 1, 50) == 50
