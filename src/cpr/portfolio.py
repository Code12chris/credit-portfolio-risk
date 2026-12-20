"""Credit portfolio: the input data of the one-factor model.

A portfolio is a pandas DataFrame with one row per obligor and the columns

    ead   exposure at default (EUR)        >= 0
    pd    probability of default (1 year)  in (0, 1)
    lgd   loss given default (share)       in [0, 1]

Further columns (e.g. the PD band an obligor comes from) are allowed and
are kept unchanged.

The loss of the portfolio is
    L = sum_i EAD_i * LGD_i * D_i,   D_i = 1 if obligor i defaults, else 0,
and its expectation (independent of any correlation) is
    EL = E[L] = sum_i EAD_i * LGD_i * PD_i.

The asset correlation rho is NOT part of the portfolio. It is a model
parameter and is passed to the simulation, so that the same portfolio
can be evaluated for different rho.

Note on names: pandas is imported as "pand" (not the usual "pd"), so it
cannot be confused with the column "pd". Columns are always accessed as
df["pd"], never as df.pd.
"""

import numpy as np
import pandas as pand

COLUMNS = ["ead", "pd", "lgd"]


# =============================================================================
# validate_portfolio
# -----------------------------------------------------------------------------
# Checks a portfolio once and returns a cleaned copy. All later functions
# (simulation, risk measures) call this first and can then rely on valid
# input.
#
# 1. The columns ead, pd and lgd must exist and the portfolio must not be
#    empty (an empty portfolio would divide by zero when loss rates are
#    computed as L / sum(EAD * LGD)).
# 2. The three columns are converted to float. df.copy() makes sure the
#    caller's DataFrame is never changed.
# 3. All values must be finite (no NaN, no inf).
# 4. Value ranges as above. PD is strictly inside (0, 1): with PD = 0 or 1
#    the default threshold Phi^-1(PD) is -inf or +inf. There is no default
#    risk left to model (PD = 1 is an already defaulted loan, covered by
#    provisions, PD = 0 contradicts the regulatory PD floors).
#
# The range checks are written as "all values satisfy the condition":
# a NaN makes every comparison False, so it could not slip through.
# =============================================================================
def validate_portfolio(df: pand.DataFrame) -> pand.DataFrame:
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    if len(df) == 0:
        raise ValueError("portfolio must not be empty")

    df = df.copy()
    df[COLUMNS] = df[COLUMNS].astype(float)

    for c in COLUMNS:
        if not np.all(np.isfinite(df[c])):
            raise ValueError(f"{c} contains NaN or inf")

    _check(df["ead"] >= 0, "ead", ">= 0")
    _check((df["pd"] > 0) & (df["pd"] < 1), "pd", "in (0, 1)")
    _check((df["lgd"] >= 0) & (df["lgd"] <= 1), "lgd", "in [0, 1]")
    return df


# =============================================================================
# homogeneous_portfolio
# -----------------------------------------------------------------------------
# n identical obligors with the same EAD, PD and LGD. This is the "large
# homogeneous portfolio" of the Vasicek model, used to test the simulation
# against the LHP distribution. The result is validated like every
# portfolio.
# =============================================================================
def homogeneous_portfolio(n: int, ead: float, pd: float, lgd: float) -> pand.DataFrame:
    df = pand.DataFrame({"ead": np.full(n, ead),
                         "pd": np.full(n, pd),
                         "lgd": np.full(n, lgd)})
    return validate_portfolio(df)


# =============================================================================
# expected_loss
# -----------------------------------------------------------------------------
# EL = sum_i EAD_i * LGD_i * PD_i
# The expected loss does not depend on the correlation between defaults
# (expectation is linear). float() returns a plain Python number.
# =============================================================================
def expected_loss(df: pand.DataFrame) -> float:
    df = validate_portfolio(df)
    return float((df["ead"] * df["lgd"] * df["pd"]).sum())


# =============================================================================
# _check
# -----------------------------------------------------------------------------
# Helper for the range checks: raises a ValueError naming the column and
# the number of entries that violate the condition, e.g.
#   "pd must be in (0, 1); 3 entries violate this"
# The column name in the message lets tests check that the right error is
# raised (pytest.raises(ValueError, match="pd")).
# =============================================================================
def _check(ok: pand.Series, name: str, condition: str) -> None:
    if not ok.all():
        count = int((~ok).sum())
        raise ValueError(f"{name} must be {condition}; {count} entries violate this")
