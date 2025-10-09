"""
Code for recursively iterating over child models of a parent model
Ensures that target models are listed in topological order
"""

from collections import defaultdict
from itertools import zip_longest
from maskhub import joins


def get_paths(model, path=None, IGNORE_MODEL_PATHS=None):
    """Depth-first iteration over all children of a model"""
    path = path or []
    IGNORE_MODEL_PATHS = IGNORE_MODEL_PATHS or []
    neighborhood = joins.GRAPH.get(model, {})
    filtered_neighborhood_items = {k: v for k, v in neighborhood.items() if k not in IGNORE_MODEL_PATHS}.items()
    targets = [
        t for t, rs in filtered_neighborhood_items for r in rs if r.direction.name == "ONETOMANY"
    ]
    if targets:
        for target in targets:
            for pp in get_paths(target, path + [model]):
                yield pp
    else:
        yield path + [model]


def implicit_order_merge(*lists):
    """
    Merge any number of lists, making sure that the relative order of the items
    in the original lists are maintained. Items MUST have equality operator
    defined, and MUST be hashable.

    >>> ''.join(implicit_order_merge('cde', 'xyc'))
    'xycde'
    >>> ''.join(implicit_order_merge('bcdhi', 'abdefgh'))
    'abcdefghi'
    >>> ''.join(implicit_order_merge('ab', 'cd'))
    'abcd'  # any answer is valid if a is before b and c is before d
    >>> ''.join(implicit_order_merge('cd', 'bc', 'ab', 'bc', 'ad'))
    'abcd'
    >>> ''.join(implicit_order_merge('abc', 'adb', 'acd'))
    Exception: Deadlock detected with options b, d, c after {'a'}
    """
    prereqs = defaultdict(set)
    for one_list in lists:
        for after, before in zip(one_list[1:], one_list):
            prereqs[after].add(before)
    seen = set()

    def loop_until_seen(ls):
        for val in ls:
            while val not in seen:
                yield val

    iterables = zip_longest(*map(loop_until_seen, lists))
    for heads in (tuple(filter(None, i)) for i in iterables):
        for head in heads:
            if prereqs[head].issubset(seen):
                yield head
                seen.add(head)
                break
        else:
            options = ", ".join(map(str, heads))
            raise Exception(f"Deadlock detected with options {options} after {seen}")
