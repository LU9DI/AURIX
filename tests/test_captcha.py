import random
from aurix.captcha import attempt_read, render_synthetic

BASE = dict(user_present=True, user_authorized=True,
            site_prohibits_agents=False, own_fixture=True)

def test_synthetic_read_and_guardrails():
    grid = render_synthetic("ABC23", rng=random.Random(7), noise=0.0)
    assert attempt_read(grid, **BASE)["text"] == "ABC23"
    for override in (dict(site_prohibits_agents=True),
                     dict(user_present=False), dict(user_authorized=False),
                     dict(credential_involved=True),
                     dict(own_fixture=False), dict(attempts_used=1)):
        out = attempt_read(grid, **{**BASE, **override})
        assert out["action"] != "read" and "text" not in out
