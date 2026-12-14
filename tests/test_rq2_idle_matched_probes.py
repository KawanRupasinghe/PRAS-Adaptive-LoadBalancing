"""Unit tests for RQ2 pilot labeling. These do not run Docker or claim validity."""
import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "rq2_idle_matched_probes", ROOT / "scripts" / "rq2_idle_matched_probes.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_preference_label_correct():
    assert mod.label_preference([10, 15, 20], 0) == "clearly_correct"


def test_preference_label_wrong():
    assert mod.label_preference([20, 10, 30], 0) == "clearly_incorrect"


def test_preference_label_ambiguous():
    assert mod.label_preference([10, 10.5, 11], 0) == "ambiguous"


def test_preference_label_boundary():
    assert mod.label_preference([9, 10, 20], 0) == "clearly_correct"
    assert mod.label_preference([10, 9, 20], 0) == "clearly_incorrect"


def test_summary_with_missing_denominator_is_null():
    rows = [
        {"monitoring_ms": 100, "context": "normal", "label": "clearly_correct", "abstained": 1},
        {"monitoring_ms": 100, "context": "normal", "label": "ambiguous", "abstained": 0},
    ]
    s = mod.summarize_reference_rows(rows)[0]
    assert s["detection_rate"] is None
    assert s["false_alert_rate"] == 1.0
    assert s["abstention_rate"] == 0.5


def test_summary_detection_and_false_alert():
    rows = [
        {"monitoring_ms": 20, "context": "slow", "label": "clearly_incorrect", "abstained": 1},
        {"monitoring_ms": 20, "context": "slow", "label": "clearly_incorrect", "abstained": 0},
        {"monitoring_ms": 20, "context": "slow", "label": "clearly_correct", "abstained": 1},
        {"monitoring_ms": 20, "context": "slow", "label": "clearly_correct", "abstained": 0},
    ]
    s = mod.summarize_reference_rows(rows)[0]
    assert s["detection_rate"] == 0.5
    assert s["false_alert_rate"] == 0.5


def test_reference_rejects_nonidle():
    data = {
        "policy": "pras", "candidate_predictions_ms": [10, 20, 30],
        "predicted_preferred_worker": 0, "abstained": True,
        "candidate_features_snapshot": [
            {"local_outstanding": 1, "reported_outstanding": 0},
            {"local_outstanding": 0, "reported_outstanding": 0},
            {"local_outstanding": 0, "reported_outstanding": 0},
        ],
    }
    try:
        mod.check_reference(data)
    except RuntimeError as exc:
        assert "not idle" in str(exc)
    else:
        raise AssertionError("A non-idle decision was accepted")
