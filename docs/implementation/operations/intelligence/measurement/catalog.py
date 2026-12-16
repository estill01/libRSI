"""Public, synthetic settings available to the planner before the trial."""

from dataclasses import dataclass

FAMILIES = 64
# Eight lookups, sixteen items. Keys within a hot group are uniformly likely.
ORDERS = {
    "stop": tuple(range(16)),
    "own": tuple(k for i in range(8) for k in (i, 15 - i)),
    "buy": tuple(reversed(range(16))),
    "pair": (*range(12, 16), *range(12)),
}
KEYS = {"head": range(4), "tail": range(12, 16)}
# Counts out of eight for correct, inverted and missing reports.
REPORTS = ("sample", "test", "lab")
MODEL = {"sample": (5, 1, 2), "test": (7, 1, 0), "lab": (7, 0, 1)}
ACTIONS = ("own", "buy", "pair")
ARMS = ("stop", *ACTIONS, *REPORTS, "direct", "adaptive")


@dataclass(frozen=True)
class Terms:
    family: int

    @property
    def tail(self):
        return (1, 3, 5, 7)[self.family % 4]

    @property
    def cash(self):
        return (12, 31)[self.family // 4 % 2]

    @property
    def rate(self):
        return (1, 3)[self.family // 16 % 2]

    @property
    def price(self):
        return (4, 9)[self.family // 32]

    @property
    def labor(self):
        return 2 if self.family % 5 else 6

    @property
    def sponsor_gain(self):
        return 5 if self.family % 3 else 1

    def charges(self, sponsored):
        # Cash and wait. The direct route includes all setup and usage charges.
        buy = (5, 19)[self.family // 8 % 2]
        return {
            "stop": (0, 0),
            "own": (4, 0),
            "buy": (buy, 0),
            "pair": (buy + 8, 0),
            "sample": (1, 1),
            "test": (3, 1),
            "lab": (self.price - 2 * sponsored, 2),
        }

    def authority(self, worker):
        licenses = self.family % 11 != 0
        return {
            "own": True,
            "buy": licenses,
            "pair": licenses and self.family % 7 != 0,
            "sample": True,
            "test": self.family % 6 != 0,
            "lab": worker,
        }
