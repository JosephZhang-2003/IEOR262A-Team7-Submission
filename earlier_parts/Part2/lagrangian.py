"""Exact demand-relaxed oracles and supergradient ascent for CFL and Track C."""
from dataclasses import dataclass

import numpy as np


@dataclass
class Evaluation:
    value: float
    gradient: np.ndarray
    modes: np.ndarray


class Lagrangian:
    def __init__(self, inst, track):
        self.demand = np.asarray(inst["d"])
        self.total_demand = int(self.demand.sum())
        self.cost = np.array([[inst["c"][i, j] for j in inst["J"]] for i in inst["I"]])
        small_capacity = np.asarray(inst["q"])
        small_fixed = np.asarray(inst["f"])
        self.capacity = np.stack([np.zeros_like(small_capacity), small_capacity], axis=1)
        self.fixed = np.stack([np.zeros_like(small_fixed), small_fixed], axis=1)
        if track == "modular":
            self.capacity = np.column_stack((self.capacity, inst["q2"]))
            self.fixed = np.column_stack((self.fixed, inst["f2"]))
        self.sites = np.arange(len(small_capacity))
        self.deficits = np.arange(self.total_demand + 1)
        self.remaining = np.maximum(self.deficits - self.capacity[:, :, None], 0)

    def cover_modes(self, mode_cost):
        """DP on remaining integer capacity required, followed by reconstruction."""
        future = np.full(self.total_demand + 1, np.inf)
        future[0] = 0
        choices = np.empty((len(self.sites), len(future)), dtype=np.int8)
        for i in reversed(self.sites):
            candidate = mode_cost[i, :, None] + future[self.remaining[i]]
            choices[i] = np.argmin(candidate, axis=0)
            future = np.take_along_axis(candidate, choices[i][None, :], axis=0)[0]
        modes = np.empty(len(self.sites), dtype=np.int8)
        deficit = self.total_demand
        for i in self.sites:
            modes[i] = choices[i, deficit]
            deficit = self.remaining[i, modes[i], deficit]
        assert deficit == 0
        return modes

    def evaluate(self, multipliers, *, boxed=True, cover=False):
        reduced = self.cost - multipliers
        if boxed:
            order = np.argsort(reduced, axis=1, kind="stable")
            sorted_cost = np.take_along_axis(reduced, order, axis=1)
            upper = self.demand[order]
            prefix = np.cumsum(upper, axis=1) - upper
            amount = np.clip(self.capacity[:, :, None] - prefix[:, None, :],
                             0, upper[:, None, :])
            amount *= (sorted_cost < 0)[:, None, :]
            mode_cost = self.fixed + np.einsum("ijk,ik->ij", amount, sorted_cost)
        else:
            cheapest = np.argmin(reduced, axis=1)
            rate = np.minimum(0, reduced[self.sites, cheapest])
            mode_cost = self.fixed + self.capacity * rate[:, None]
        modes = self.cover_modes(mode_cost) if cover else np.argmin(mode_cost, axis=1)
        if boxed:
            delivered = np.bincount(order.ravel(), weights=amount[self.sites, modes].ravel(),
                                    minlength=len(self.demand))
        else:
            shipped = self.capacity[self.sites, modes] * (rate < 0)
            delivered = np.bincount(cheapest, weights=shipped, minlength=len(self.demand))
        value = self.demand @ multipliers + mode_cost[self.sites, modes].sum()
        return Evaluation(float(value), self.demand - delivered, modes)


def ascend(oracle, start, *, boxed, cover=False, target=None, iterations=2000):
    """Use Polyak steps with a known exact target, or normalized diminishing steps."""
    multipliers = np.array(start, dtype=float)
    best_value = -np.inf
    trace = []
    for k in range(iterations + 1):
        evaluation = oracle.evaluate(multipliers, boxed=boxed, cover=cover)
        if evaluation.value > best_value:
            best_value = evaluation.value
            best_at = k
            best_multipliers = multipliers.copy()
        norm = np.linalg.norm(evaluation.gradient)
        trace.append((evaluation.value, best_value, float(norm)))
        if norm == 0 or (target is not None and target - best_value <= 1e-6):
            break
        if target is None:
            length = 0.8 * np.sqrt(multipliers.size) / (1 + k / 20) ** 0.8
        else:
            length = 1.6 * (target - evaluation.value) / norm
        multipliers += (length / norm) * evaluation.gradient
    return dict(initial=trace[0][0], best=best_value, best_at=best_at,
                evaluations=len(trace), multipliers=best_multipliers.tolist(),
                trace=trace)
