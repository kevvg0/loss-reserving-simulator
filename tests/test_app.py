import pytest
from streamlit.testing.v1 import AppTest

from reserving.simulator import ROOT


@pytest.mark.parametrize("source", ["Simulate one", "GenIns (textbook)", "RAA (textbook)", "Upload a CSV"])
def test_app_runs(source):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    app.radio[0].set_value(source).run()
    assert not app.exception
    if source.startswith("GenIns"):
        assert app.metric[0].value == "18,680,856"


def test_every_scenario_runs():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    for s in ("lumpy", "speed_up", "slow_down", "inflation"):
        app.selectbox[0].set_value(s).run()
        assert not app.exception
