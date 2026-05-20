"""
subset_sum.py — Classic subset-sum solver for fraud detection.

Given amounts [a1, a2, ...] and a target T, find subsets whose sum is
exactly T (or within a tolerance). Used to detect patterns like:
  - Many deposits that together cross a reporting threshold
  - Payments that exactly match an invoice total (possible collusion)

This module uses backtracking with pruning (good for teaching; n should stay small).
"""

# Safety limits so the API cannot hang on huge inputs.
MAX_TRANSACTIONS = 28
MAX_SOLUTIONS = 20


def find_subsets(
    amounts_cents: list[int],
    target_cents: int,
    tolerance_cents: int = 0,
    max_solutions: int = MAX_SOLUTIONS,
    min_subset_size: int = 2,
) -> list[list[int]]:
    """
    Find subsets of `amounts_cents` (by index) whose sum is in
    [target - tolerance, target + tolerance].

    Args:
        amounts_cents: List of transaction amounts in cents.
        target_cents: Target sum to match (e.g. 5000000 for $50,000).
        tolerance_cents: Allow sum within ± tolerance (default 0 = exact).
        max_solutions: Stop after finding this many subsets.
        min_subset_size: Ignore subsets smaller than this (single txs are usually not "structuring").

    Returns:
        List of subsets; each subset is a list of indices into amounts_cents.
    """
    n = len(amounts_cents)
    if n > MAX_TRANSACTIONS:
        raise ValueError(
            f"Too many transactions ({n}). Maximum is {MAX_TRANSACTIONS} for this solver."
        )

    low = target_cents - tolerance_cents
    high = target_cents + tolerance_cents

    # Sort indices by descending amount → prune search tree faster.
    indices = sorted(range(n), key=lambda i: amounts_cents[i], reverse=True)

    solutions: list[list[int]] = []
    current: list[int] = []

    def is_in_range(total: int) -> bool:
        return low <= total <= high

    def search(pos: int, running_sum: int) -> None:
        if len(solutions) >= max_solutions:
            return

        if pos >= n:
            return

        # Prune: even if we take all remaining amounts, can we reach `low`?
        remaining_max = sum(amounts_cents[indices[i]] for i in range(pos, n))
        if running_sum + remaining_max < low:
            return

        # Prune: if we already exceed `high`, stop (amounts are positive).
        if running_sum > high:
            return

        # Choice 1: skip transaction at indices[pos]
        search(pos + 1, running_sum)

        # Choice 2: include this transaction
        idx = indices[pos]
        amount = amounts_cents[idx]
        if running_sum + amount <= high:
            current.append(idx)
            if is_in_range(running_sum + amount) and len(current) >= min_subset_size:
                solutions.append(current.copy())
            search(pos + 1, running_sum + amount)
            current.pop()

    search(0, 0)
    return solutions


def cents_to_dollars(cents: int) -> float:
    """Convert cents to dollars for JSON responses (display only)."""
    return round(cents / 100.0, 2)
