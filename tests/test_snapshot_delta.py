import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cqupt_ele import snapshot_delta, snapshot_fee_delta


def test_snapshot_delta_uses_difference_when_counter_keeps_increasing():
    previous = {"reading": 365.0, "fee": 180.9}
    current = {"reading": 376.0, "fee": 186.84}

    assert snapshot_delta(previous, current) == 11.0
    assert snapshot_fee_delta(previous, current) == 5.94


def test_snapshot_delta_uses_current_period_value_when_counter_resets():
    previous = {"reading": 376.0, "fee": 186.84}
    current = {"reading": 13.0, "fee": 0.0}

    assert snapshot_delta(previous, current) == 13.0
    assert snapshot_fee_delta(previous, current) == 0.0


def test_snapshot_fee_delta_uses_current_period_fee_when_fee_counter_resets_with_value():
    previous = {"reading": 376.0, "fee": 186.84}
    current = {"reading": 18.0, "fee": 2.7}

    assert snapshot_delta(previous, current) == 18.0
    assert snapshot_fee_delta(previous, current) == 2.7
