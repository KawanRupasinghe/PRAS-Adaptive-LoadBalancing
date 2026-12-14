"""One-time, conservative patch against PRAS's fairness-fix branch.

Creates .bak.dec14 backups and does not partially modify files when an expected
source marker has moved. Run from the repository root.
"""
from pathlib import Path
import ast


def replace_exact(source: str, old: str, new: str, label: str) -> str:
    occurrences = source.count(old)
    if occurrences != 1:
        raise RuntimeError(f"{label}: expected 1 source match, found {occurrences}. Verify branch and code before patching.")
    return source.replace(old, new, 1)


def patch_app(s: str) -> str:
    s = replace_exact(s,
'''        model_preds = ([float(x) for x in state.model.predict([[r[f] for f in FEATURES] for r in candidate_features])]
                       if state.policy in PREDICTIVE_POLICIES and state.model is not None else None)
''',
'''        model_inference_started = time.perf_counter()
        model_preds = ([float(x) for x in state.model.predict([[r[f] for f in FEATURES] for r in candidate_features])]
                       if state.policy in PREDICTIVE_POLICIES and state.model is not None else None)
        model_inference_ms = ((time.perf_counter() - model_inference_started) * 1000
                              if model_preds is not None else 0.0)
''', 'model inference')
    s = replace_exact(s,
'''            choice = choose(state.policy, model_preds, state.local, WEIGHTS, state.wrr,
                            cursor, allowances, state.fixed_margin)
''',
'''            selection_started = time.perf_counter()
            choice = choose(state.policy, model_preds, state.local, WEIGHTS, state.wrr,
                            cursor, allowances, state.fixed_margin)
            selection_only_ms = (time.perf_counter() - selection_started) * 1000
''', 'choose timer')
    s = replace_exact(s,
'''        outgoing_features = candidate_features[selected]
        selected_prediction = model_preds[selected] if model_preds is not None else None
        chosen_age = outgoing_features["report_age_ms"]
''',
'''        outgoing_features = candidate_features[selected]
        selected_prediction = model_preds[selected] if model_preds is not None else None
        chosen_age = outgoing_features["report_age_ms"]
        selected_policy = state.policy
        # Snapshot *before* the request runs: these values explain the actual decision.
        candidate_predictions_ms = ([round(v, 4) for v in model_preds]
                                    if model_preds is not None else None)
        candidate_error_allowances_ms = ([round(v, 4) for v in allowances]
                                         if allowances is not None else None)
        candidate_features_snapshot = [dict(features) for features in candidate_features]
        preference_gap_ms = ((model_preds[choice.top_two[1]] - model_preds[choice.top_two[0]])
                             if choice.top_two is not None and model_preds is not None else None)
        predicted_preferred_worker = choice.top_two[0] if choice.top_two is not None else None
''', 'decision snapshots')
    s = replace_exact(s,
'''    started = time.perf_counter()
    try:
        worker_res = await state.client.post(URLS[selected] + "/work", json={"request_id":rid,"units":request.units})
        worker_res.raise_for_status()
        worker_data = worker_res.json()
''',
'''    started = time.perf_counter()
    completed_ok = False
    try:
        worker_res = await state.client.post(URLS[selected] + "/work", json={"request_id":rid,"units":request.units})
        worker_res.raise_for_status()
        worker_data = worker_res.json()
        completed_ok = True
''', 'worker success flag')
    s = replace_exact(s,
'''            if selected_prediction is not None:
                state.errors[selected].append(abs(observed - selected_prediction))
''',
'''            if completed_ok and selected_prediction is not None:
                state.errors[selected].append(abs(observed - selected_prediction))
''', 'successful errors only')
    s = replace_exact(s,
'''    return {"request_id":rid,"policy":state.policy,"worker_idx":selected,
''',
'''    return {"request_id":rid,"policy":selected_policy,"worker_idx":selected,
''', 'selected policy logging')
    s = replace_exact(s,
'''            "queue_wait_ms":worker_data.get("queue_wait_ms"), "service_ms":worker_data.get("service_ms")}
''',
'''            "queue_wait_ms":worker_data.get("queue_wait_ms"), "service_ms":worker_data.get("service_ms"),
            "candidate_predictions_ms":candidate_predictions_ms,
            "candidate_error_allowances_ms":candidate_error_allowances_ms,
            "candidate_features_snapshot":candidate_features_snapshot,
            "predicted_preferred_worker":predicted_preferred_worker,
            "preference_gap_ms":round(preference_gap_ms,4) if preference_gap_ms is not None else None,
            "model_inference_ms":round(model_inference_ms,4),
            "selection_only_ms":round(selection_only_ms,4),
            "selected_prediction_abs_error_ms":(round(abs(observed - selected_prediction),4)
                                                if selected_prediction is not None else None)}
''', 'response diagnostic fields')
    return s


def patch_loadgen(s: str) -> str:
    s = replace_exact(s,
'''          "reported_outstanding", "report_age_ms_feature", "queue_wait_ms", "service_ms"]
''',
'''          "reported_outstanding", "report_age_ms_feature", "queue_wait_ms", "service_ms",
          "candidate_predictions_json", "candidate_error_allowances_json", "candidate_features_json",
          "predicted_preferred_worker", "preference_gap_ms", "model_inference_ms",
          "selection_only_ms", "selected_prediction_abs_error_ms"]
''', 'CSV header')
    s = replace_exact(s,
'''                                queue_wait_ms=body.get("queue_wait_ms"),service_ms=body.get("service_ms"))
''',
'''                                queue_wait_ms=body.get("queue_wait_ms"),service_ms=body.get("service_ms"),
                                candidate_predictions_json=json.dumps(body.get("candidate_predictions_ms")),
                                candidate_error_allowances_json=json.dumps(body.get("candidate_error_allowances_ms")),
                                candidate_features_json=json.dumps(body.get("candidate_features_snapshot")),
                                predicted_preferred_worker=body.get("predicted_preferred_worker"),
                                preference_gap_ms=body.get("preference_gap_ms"),
                                model_inference_ms=body.get("model_inference_ms"),
                                selection_only_ms=body.get("selection_only_ms"),
                                selected_prediction_abs_error_ms=body.get("selected_prediction_abs_error_ms"))
''', 'CSV diagnostic values')
    return s


def main():
    paths = [Path('scheduler/app.py'), Path('scripts/loadgen.py')]
    if not all(p.exists() for p in paths):
        raise SystemExit('Run from repository root containing scheduler/app.py and scripts/loadgen.py.')
    current = {p: p.read_text(encoding='utf-8') for p in paths}
    if ('candidate_predictions_ms' in current[paths[0]] and
            'candidate_predictions_json' in current[paths[1]]):
        print('Instrumentation already present. Nothing changed.')
        return
    if 'PREDICTIVE_POLICIES' not in current[paths[0]] or 'lor_index' not in current[paths[0]]:
        raise SystemExit('Requires fix/scheduling-fairness-and-inference branch, not the older main version.')
    new = {paths[0]: patch_app(current[paths[0]]), paths[1]: patch_loadgen(current[paths[1]])}
    for p, value in new.items():
        ast.parse(value, filename=str(p))
    for p in paths:
        backup = p.with_name(p.name + '.bak.dec14')
        if backup.exists():
            raise SystemExit(f'{backup} already exists. No changes made; inspect before retrying.')
    for p in paths:
        p.with_name(p.name + '.bak.dec14').write_text(current[p], encoding='utf-8')
        p.write_text(new[p], encoding='utf-8')
        print('Patched', p)
    print('Validation: both patched files parse successfully. Run pytest and rebuild scheduler.')

if __name__ == '__main__':
    main()
