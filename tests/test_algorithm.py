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
