"""Smoke tests for the non-Docker scripts in the Dec 14 update package.

Run from repository root after unzipping: pytest -q tests/test_experiment_tools.py
"""
import importlib.util
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


def test_experiment_blocks_repeatable():
    m=load('runner_14','scripts/experiment_runner.py')
    class Args:
        monitoring_ms=[20,100]
        rates=[30,40]
        seeds=[501,502]
        policies=['catboost','wrr','pras','fixed_margin']
    first=list(m.planned(Args))
    second=list(m.planned(Args))
    assert first==second
    assert len(first)==2*2*2*4
    for i in range(0,len(first),4):
        block=first[i:i+4]
        assert len({x[0] for x in block})==1
        assert {x[-1] for x in block}==set(Args.policies)
        assert sorted(x[1] for x in block)==[1,2,3,4]


def test_source_patch_rejects_wrong_branch_marker():
    m=load('patch_14','scripts/apply_instrumentation.py')
    assert m.replace_exact('abc xyz','abc','ABC','test')=='ABC xyz'
    import pytest
    with pytest.raises(RuntimeError):
        m.replace_exact('abc abc','abc','ABC','duplicate')


def test_slowdown_source_contains_restore_guard():
    text=(ROOT/'scripts/slowdown_trial.py').read_text()
    assert 'finally:' in text
    assert "run('docker','update','--cpus',str(original_cpus),cid)" in text


def test_dashboard_does_not_ship_fake_results():
    source=(ROOT/'dashboard.py').read_text()
    assert 'No experiment data loaded' in source
    assert "rglob('*.csv')" in source
