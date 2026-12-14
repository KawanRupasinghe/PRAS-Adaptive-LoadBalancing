"""Pure scheduling rules, separated from networking for unit tests."""
from collections import defaultdict, deque
from dataclasses import dataclass
import numpy as np

class SmoothWRR:
    """Stateful smooth Weighted Round Robin; state kept for each candidate pair."""
    def __init__(self):
        self.current = defaultdict(float)

    def select(self, candidate_indices, weights):
        candidates = tuple(sorted(candidate_indices))
        total = sum(float(weights[i]) for i in candidates)
        if not candidates or total <= 0:
            raise ValueError("Candidates require positive weights")
        for i in candidates:
            self.current[(candidates, i)] += float(weights[i])
        winner = max(candidates, key=lambda i: (self.current[(candidates, i)], -i))
        self.current[(candidates, winner)] -= total
        return winner

@dataclass
class Choice:
    worker: int
    abstained: bool = False
    prs_ms: float | None = None
    top_two: tuple[int, int] | None = None


def choose(policy, predictions, local_counts, weights, wrr, rr_state,
           error_allowances=None, fixed_margin_ms=10.0):
    n = len(weights)
    if policy == "rr":
        return Choice(rr_state % n)
    if policy == "wrr":
        return Choice(wrr.select(tuple(range(n)), weights))
    if policy == "lor":
        return Choice(min(range(n), key=lambda i: (local_counts[i], (i - rr_state) % n)))
    if predictions is None:
        raise ValueError(f"Policy {policy} requires a trained CatBoost model")
    top = sorted(range(n), key=lambda i: (float(predictions[i]), i))
    a, b = top[:2]
    gap = float(predictions[b]) - float(predictions[a])
    if policy == "catboost":
        return Choice(a, top_two=(a, b))
    if policy == "fixed_margin":
        abstain = gap <= float(fixed_margin_ms)
        return Choice(wrr.select((a,b), weights) if abstain else a, abstain,
                      top_two=(a,b))
    if policy == "pras":
        if error_allowances is None:
            raise ValueError("PRAS requires historical absolute error allowances")
        ea, eb = float(error_allowances[a]), float(error_allowances[b])
        if ea < 0 or eb < 0:
            raise ValueError("Error allowances cannot be negative")
        prs = gap - (ea + eb)
        abstain = prs <= 0
        return Choice(wrr.select((a,b), weights) if abstain else a, abstain,
                      prs_ms=prs, top_two=(a,b))
    raise ValueError(f"Unknown policy {policy}")


def error_allowance(history, calibration_ms: float, q=0.8, minimum_samples=5):
    return max(0.0, float(np.quantile(list(history), q))) if len(history) >= minimum_samples else max(0.0, float(calibration_ms))
