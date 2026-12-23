"""oss-pulse: explainable GitHub repository health analysis for maintainers."""

from .metrics import analyze_snapshot, bus_factor, gini_coefficient, herfindahl_index

__version__ = "0.1.0"
__all__ = ["__version__", "analyze_snapshot", "bus_factor", "gini_coefficient", "herfindahl_index"]
