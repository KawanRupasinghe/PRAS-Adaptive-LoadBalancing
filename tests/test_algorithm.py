import asyncio
from unittest.mock import Mock
from scheduler import app
from collections import deque
import pytest
from scheduler.algorithm import SmoothWRR,choose,error_allowance


def test_rr_and_lor():
    w=SmoothWRR()
    assert choose("rr",None,[0,0,0],[3,2,1],w,1).worker == 1
    assert choose("lor",None,[2,1,3],[3,2,1],w,0).worker == 1


def test_wrr_capacity_share_over_six_requests():
    w=SmoothWRR()
    selected=[choose("wrr",None,[0]*3,[3,2,1],w,0).worker for _ in range(6)]
    assert [selected.count(i) for i in range(3)] == [3,2,1]


def test_pras_trusts_when_gap_larger_than_errors():
    w=SmoothWRR()
    x=choose("pras",[100,140,200],[0,0,0],[3,2,1],w,0,[5,7,10])
    assert x.worker == 0 and not x.abstained and x.prs_ms==28


def test_pras_abstains_for_uncertain_top_two():
    w=SmoothWRR()
    x=choose("pras",[100,106,200],[0,0,0],[3,2,1],w,0,[6,7,10])
    assert x.abstained and x.prs_ms == -7 and x.worker in (0,1)


def test_fixed_margin_uses_same_fallback_as_pras():
    w1,w2=SmoothWRR(),SmoothWRR()
    a=choose("pras",[100,106,200],[0,0,0],[3,2,1],w1,0,[6,7,10])
    b=choose("fixed_margin",[100,106,200],[0,0,0],[3,2,1],w2,0,fixed_margin_ms=10)
    assert a.worker == b.worker


def test_absolute_error_allowance_is_nonnegative():
    assert error_allowance(deque([1,2,3,4,5]),2) >= 0
    assert error_allowance(deque([]),3) == 3


def test_empty_model_rejected():
    with pytest.raises(ValueError):
        choose("pras",None,[0,0,0],[1,1,1],SmoothWRR(),0,[1,1,1])


@pytest.fixture
def scheduler(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "MODEL_DIR", tmp_path)
    state = app.Scheduler()
    monkeypatch.setattr(app, "state", state)
    state.model = Mock()
    state.model.predict.return_value = [140, 100, 200]
    state.calibration = [5, 7, 10]

    async def post(url, json):
        selected = app.URLS.index(url.removesuffix("/work"))
        assert state.local[selected] == before[selected] + 1
        response = Mock()
        response.json.return_value = {"worker": "test"}
        return response

    state.client = Mock(post=post)
    before = []

    def dispatch(counts):
        before[:] = counts
        state.local = counts.copy()
        result = asyncio.run(app.route(app.RouteRequest()))
        assert state.local == counts
        return result

    return state, dispatch


def test_lor_rotates_from_last_selection_across_changing_minima(scheduler):
    state, dispatch = scheduler
    state.policy = "lor"
    counts = [[0, 0, 0]] * 3 + [[2, 0, 0]] * 4 + [[0, 1, 0], [2, 2, 1]]
    for loads, expected in zip(counts, [0, 1, 2, 1, 2, 1, 2, 0, 2]):
        worker = dispatch(loads)["worker_idx"]
        assert loads[worker] == min(loads)
        assert worker == expected


@pytest.mark.parametrize("policy", ["rr", "wrr", "lor"])
def test_baselines_skip_loaded_model(scheduler, policy):
    state, dispatch = scheduler
    state.policy = policy
    result = dispatch([0, 0, 0])
    state.model.predict.assert_not_called()
    assert result["predicted_latency_ms"] is None
    assert set(result["chosen_features"]) == set(app.FEATURES)
    assert not any(state.errors)


@pytest.mark.parametrize("policy", ["catboost", "fixed_margin", "pras"])
def test_predictive_routes(scheduler, policy):
    state, dispatch = scheduler
    state.policy = policy
    result = dispatch([0, 0, 0])
    state.model.predict.assert_called_once_with(
        [[i, weight, 2, 0, 0, 2000.0] for i, weight in enumerate(app.WEIGHTS)]
    )
    assert result["worker_idx"] == 1 and not result["abstained"]
    assert result["predicted_latency_ms"] == 100
    assert result["prs_ms"] == (28 if policy == "pras" else None)
    assert list(map(len, state.errors)) == [0, 1, 0]


def test_pras_abstains_at_zero_score(scheduler):
    state, dispatch = scheduler
    state.policy = "pras"
    state.model.predict.return_value = [112, 100, 200]
    result = dispatch([0, 0, 0])
    assert result["prs_ms"] == 0 and result["abstained"]
    assert result["worker_idx"] in result["top_two"] == [1, 0]
