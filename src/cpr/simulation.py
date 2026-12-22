"""Monte Carlo simulation of portfolio losses in the Vasicek one-factor model.

The model
---------
For every scenario k = 1, ..., N and every obligor i = 1, ..., n:

    1. economy           Z           ~ N(0, 1)   one value per scenario
    2. individual risk   eps_i       ~ N(0, 1)   independent per obligor
    3. creditworthiness  A_i = sqrt(rho_i) * Z + sqrt(1 - rho_i) * eps_i
    4. default           D_i = 1  if  A_i < c_i = Phi^-1(PD_i),  else 0
    5. loss              L   = sum_i EAD_i * LGD_i * D_i

The result is an array of N simulated annual losses. Its distribution is
the loss distribution of the portfolio; risk_measures.py reads EL, VaR
and ES from it.

The asset correlation rho is a model parameter (not part of the
portfolio). It can be one number for all obligors or one value per
obligor, e.g. the regulatory IRB correlation R(PD_i).
"""

import numpy as np
import pandas as pand
from scipy.stats import norm

from cpr.portfolio import validate_portfolio


# =============================================================================
# simulate_losses
# -----------------------------------------------------------------------------
# Simulates n_sims annual portfolio losses (steps 1-5 above).
#
# Arguments
#   df          portfolio DataFrame (columns ead, pd, lgd), validated first
#   rho         asset correlation in [0, 1]: one number, or an array with
#               one value per obligor (length n)
#   n_sims      number of scenarios N
#   batch_size  scenarios computed at once (see "Batches" below)
#   rng         random generator or seed (int). Same seed and same
#               batch_size give exactly the same losses (reproducibility).
#
# Returns an array of shape (n_sims,): one portfolio loss per scenario.
#
# Matrices instead of loops
#   Instead of looping over scenarios and obligors, a whole block of b
#   scenarios is computed at once:
#       Z         shape (b, 1)   one economy value per scenario
#       eps       shape (b, n)   one individual risk per scenario and obligor
#       A         shape (b, n)   broadcasting copies Z over all n columns
#       defaults  shape (b, n)   True/False: A < c, c has shape (n,)
#       losses    shape (b,)     defaults @ (EAD * LGD), a matrix-vector product
#   The thresholds c and the loss amounts EAD * LGD do not depend on the
#   scenario, so they are computed once before the loop.
#
# Batches
#   All scenarios at once would need an (N, n) matrix: for the LBBW
#   portfolio (n ~ 10,000) and N = 1,000,000 that is 80 GB. With blocks of
#   b = 1,000 scenarios one block needs about 80 MB. The result array of
#   length N is created in advance and filled block by block.
# =============================================================================
def simulate_losses(df: pand.DataFrame, rho, n_sims: int,
                    batch_size: int = 1_000, rng=None) -> np.ndarray:
    df = validate_portfolio(df)
    n = len(df)
    rho = _check_rho(rho, n)
    if n_sims < 1 or batch_size < 1:
        raise ValueError("n_sims and batch_size must be at least 1")
    rng = np.random.default_rng(rng)

    # quantities that do not change between scenarios
    c = norm.ppf(df["pd"].to_numpy())                            # thresholds, (n,)
    loss_if_default = (df["ead"] * df["lgd"]).to_numpy()         # EAD * LGD, (n,)
    w_systematic = np.sqrt(rho)                                  # (n,)
    w_idiosyncratic = np.sqrt(1.0 - rho)                         # (n,)

    losses = np.empty(n_sims)
    for start in range(0, n_sims, batch_size):
        b = min(batch_size, n_sims - start)      # the last block can be shorter

        z = rng.standard_normal((b, 1))          # economy
        eps = rng.standard_normal((b, n))        # individual risks

        # ---------------------------------------------------------------------
        # Creditworthiness A = sqrt(rho) * Z + sqrt(1 - rho) * eps
        # ---------------------------------------------------------------------
        # Each obligor's creditworthiness is split into two independent parts:
        #   Z    systematic factor (economy), ONE value per scenario, shared by all
        #   eps  idiosyncratic part, one value per obligor, independent of each other
        #
        # Why exactly these weights:
        # 1. Var(A) = rho * 1 + (1 - rho) * 1 = 1, so A is standard normal.
        #    Then P(A < Phi^-1(PD)) = PD: every obligor defaults with its own PD.
        # 2. The common Z creates dependence: Corr(A_i, A_j) = sqrt(rho_i * rho_j).
        #    rho = 0: independent defaults; larger rho: more joint defaults.
        # 3. Given Z, the obligors are independent. This is the key property of
        #    the model: it gives the LHP formula and the IRB capital formula.
        # Interpretation (Merton): A is the normalised asset value of the firm,
        # default happens if it falls below the debt threshold Phi^-1(PD).
        # ---------------------------------------------------------------------
        a = w_systematic * z + w_idiosyncratic * eps             # (b, n)

        defaults = a < c                                         # (b, n), True = default
        losses[start:start + b] = defaults @ loss_if_default     # (b,)

    return losses


# =============================================================================
# _check_rho
# -----------------------------------------------------------------------------
# Brings rho into one form: an array of length n with values in [0, 1].
# A single number is extended to all obligors (np.full), so the simulation
# has only one code path. An array must have exactly one value per obligor.
#   rho = 0  independent obligors (number of defaults is binomial)
#   rho = 1  all obligors driven only by Z (they default together)
# =============================================================================
def _check_rho(rho, n: int) -> np.ndarray:
    rho = np.asarray(rho, dtype=float)
    if rho.ndim == 0:
        rho = np.full(n, float(rho))
    if rho.shape != (n,):
        raise ValueError(f"rho must be a number or an array of length {n}, got shape {rho.shape}")
    if not np.all(np.isfinite(rho)):
        raise ValueError("rho contains NaN or inf")
    if not np.all((rho >= 0) & (rho <= 1)):
        raise ValueError("rho must be in [0, 1]")
    return rho
