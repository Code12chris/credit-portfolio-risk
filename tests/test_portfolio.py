import numpy as np

from cpr.portfolio import Portfolio


def test_portfolio_can_be_created():
    p = Portfolio(
        ead=np.array([100.0, 200.0]),
        pd=np.array([0.01, 0.02]),
        lgd=np.array([0.45, 0.45]),
    )
    assert p.n == 2


    