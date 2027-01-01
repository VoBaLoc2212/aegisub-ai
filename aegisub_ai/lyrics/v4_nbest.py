"""Bounded, development-only CTC search variants for the V4 benchmark.

No references or external language model enter the search. Acoustic arrays
are the same as the existing V4 path. Legacy prefix traversal is shared so
rank 1 at the same width/pruning/penalty retains historical tie precedence.
"""
from dataclasses import dataclass
import math
from types import MappingProxyType

from .recognition_v2_char import _add, _prefix_beams


TOKEN_TOP_K = 5
INSERTION_PENALTY = .25


@dataclass(frozen=True)
class SearchPolicy:
    name: str
    width: int
    n: int
    bypass_agreement: bool = False

    def __post_init__(self):
        if (type(self.width) is not int or self.width not in (5,10) or
                type(self.n) is not int or not 1 <= self.n <= self.width or
                type(self.bypass_agreement) is not bool or not self.name):
            raise ValueError("Search policy must use bounded width 5/10 and 1 <= N <= width")


SEARCH_POLICIES = MappingProxyType({
    "E0": SearchPolicy("E0",5,1),
    "E1": SearchPolicy("E1",5,1,True),
    "E2": SearchPolicy("E2",5,3),
    "E3": SearchPolicy("E3",5,5),
    "E4a": SearchPolicy("E4a",10,5),
    "E4b": SearchPolicy("E4b",10,10),
})


@dataclass(frozen=True)
class BeamResult:
    # Tuple of (distinct emitted character ID tuple, penalized log score).
    hypotheses: tuple
    ties: int
    returned_ties: int


def search_nbest(log_probs, policy):
    """Return up to N reachable completed prefixes from the final beam.

    This is N-best *within* the bounded prefix beam, not exhaustive exact
    CTC search. Blank and repeated-token transitions, per-frame token
    pruning and insertion penalty are unchanged. Finite completed prefixes
    are already unique by emitted ID sequence (one character per ID).
    Ties count exactly equal adjacent scores in actual stable rank order.
    """
    if not isinstance(policy, SearchPolicy):
        raise TypeError("Explicit SearchPolicy required")
    beams=_prefix_beams(log_probs,INSERTION_PENALTY,policy.width,TOKEN_TOP_K)
    ranked=[(ids,_add(*state)) for ids,state in beams.items()]
    ranked=sorted((q for q in ranked if math.isfinite(q[1])),
                  key=lambda q:q[1],reverse=True)
    if not ranked:
        raise ValueError("No reachable completed CTC path")
    returned=tuple(ranked[:policy.n])
    def ties(rows):
        return sum(a[1]==b[1] for a,b in zip(rows,rows[1:]))
    return BeamResult(returned,ties(ranked),ties(returned))
