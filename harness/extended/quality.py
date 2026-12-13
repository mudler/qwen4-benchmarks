"""Flag simple output loops without retaining generated text."""
from itertools import groupby
import re


def anomaly(text, pieces):
    """Return a review reason. A clean result cannot establish correctness."""
    if text:
        match = re.search(r"(\S)\1{31,}", text, re.DOTALL)
        if match:
            return f"{len(match.group())} identical characters"
        if any(len(m.group()) >= 48 for m in re.finditer(r"(\S.{1,63}?)\1{7,}", text, re.DOTALL)):
            return "text fragment repeated at least eight times"
    longest = max((sum(1 for _ in group) for _, group in groupby(pieces)), default=0)
    if longest >= 16:
        return f"{longest} identical stream pieces"
    return None
