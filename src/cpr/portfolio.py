"""Kreditportfolio: Exposures, Ausfallwahrscheinlichkeiten, Verlustquoten."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Portfolio:
    ead: np.ndarray   # Exposure at Default, Shape (n,)
    pd: np.ndarray    # Ausfallwahrscheinlichkeit, Shape (n,)
    lgd: np.ndarray   # Loss Given Default, Shape (n,)

    def __post_init__(self) -> None:
        pass  # TODO (morgen): Umwandlung + Validierung

    @property
    def n(self) -> int:
        """Anzahl der Schuldner."""
        return self.ead.size


    