"""Utilities for recording a linear root-node relaxation objective.

The values supplied to ``linear_objective`` must be the current MIPNODE
relaxation, not the incumbent or the global best bound.  This module is kept
independent of Gurobi so its arithmetic can be checked without a license.
"""
import math


def linear_objective(coefficients, values, constant=0.0):
    coefficients, values = list(coefficients), list(values)
    if len(coefficients) != len(values):
        raise ValueError("The objective and node relaxation have different lengths")
    terms = [float(a) * float(b) for a, b in zip(coefficients, values)]
    result = math.fsum(terms) + float(constant)
    if not math.isfinite(result):
        raise ValueError("The node relaxation objective is not finite")
    return result


def completed_root_value(samples, root_completed):
    """Return the final recorded relaxation objective only for a completed root."""
    if not root_completed or not samples:
        return None
    return samples[-1].get("root_lp_objective")


def node_relaxation_objective(node, variables, coefficients, constant=0.0):
    """Retrieve the current MIPNODE_REL vector and evaluate its objective."""
    return linear_objective(coefficients, node.cbGetNodeRel(variables), constant)
