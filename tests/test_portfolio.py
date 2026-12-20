"""Tests for cpr.portfolio."""

import numpy as np
import pandas as pand
import pytest

from cpr.portfolio import expected_loss, homogeneous_portfolio, validate_portfolio


def small_portfolio() -> pand.DataFrame:
    return pand.DataFrame({"ead": [100.0, 50.0],
                           "pd": [0.01, 0.02],
                           "lgd": [0.45, 0.40]})


# =============================================================================
# Valid portfolios
# -----------------------------------------------------------------------------
# Validation keeps the data, converts to float and does not change the
# caller's DataFrame. Extra columns (e.g. a PD band) are kept.
# =============================================================================
def test_valid_portfolio_passes():
    df = validate_portfolio(small_portfolio())
    assert len(df) == 2
    assert df["ead"].dtype == float


def test_validation_does_not_change_input():
    original = small_portfolio()
    original["ead"] = [100, 50]            # integers
    validate_portfolio(original)
    assert original["ead"].dtype != float  # caller's DataFrame unchanged


def test_extra_columns_are_kept():
    df = small_portfolio()
    df["band"] = ["0.15 to <0.25", "0.25 to <0.50"]
    assert "band" in validate_portfolio(df).columns


# =============================================================================
# Expected loss
# -----------------------------------------------------------------------------
# Small example, computed by hand:
#   EL = 100 * 0.45 * 0.01 + 50 * 0.40 * 0.02 = 0.45 + 0.40 = 0.85
# =============================================================================
def test_expected_loss_small_example():
    assert expected_loss(small_portfolio()) == pytest.approx(0.85)


# =============================================================================
# Homogeneous portfolio
# -----------------------------------------------------------------------------
# n identical obligors: EL = n * EAD * LGD * PD.
# =============================================================================
def test_homogeneous_portfolio():
    df = homogeneous_portfolio(n=1000, ead=1.0, pd=0.01, lgd=0.45)
    assert len(df) == 1000
    assert (df["pd"] == 0.01).all()
    assert expected_loss(df) == pytest.approx(1000 * 1.0 * 0.45 * 0.01)


# =============================================================================
# Invalid input
# -----------------------------------------------------------------------------
# Every check in validate_portfolio must raise a ValueError. match= checks
# that the message names the right column. parametrize runs the same test
# for each case in the list.
# =============================================================================
@pytest.mark.parametrize("column, values, match", [
    ("pd",  [0.0, 0.02],    "pd"),    # PD = 0 not allowed
    ("pd",  [1.0, 0.02],    "pd"),    # PD = 1 not allowed
    ("pd",  [np.nan, 0.02], "pd"),    # NaN
    ("lgd", [1.2, 0.40],    "lgd"),   # LGD > 1
    ("lgd", [-0.1, 0.40],   "lgd"),   # LGD < 0
    ("ead", [-1.0, 50.0],   "ead"),   # negative EAD
    ("ead", [np.inf, 50.0], "ead"),   # inf
])
def test_invalid_values_raise(column, values, match):
    df = small_portfolio()
    df[column] = values
    with pytest.raises(ValueError, match=match):
        validate_portfolio(df)


def test_missing_column_raises():
    df = small_portfolio().drop(columns="lgd")
    with pytest.raises(ValueError, match="missing"):
        validate_portfolio(df)


def test_empty_portfolio_raises():
    df = pand.DataFrame({"ead": [], "pd": [], "lgd": []})
    with pytest.raises(ValueError, match="empty"):
        validate_portfolio(df)
