"""The problem bank. P1-P5 are the same problems used in the M4 Memory Bank lab."""
from .models import Problem

PROBLEM_BANK: tuple[Problem, ...] = (
    Problem("P1", "7 × 8", 56),
    Problem("P2", "9 × 4", 36),
    Problem("P3", "12 ÷ 3", 4),
    Problem("P4", "15 − 7", 8),
    Problem("P5", "6 × 6", 36),
)
