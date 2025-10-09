"""
Tiny helper-library that analyses logical spec expressions with format of
[“P1 and P2 … and (F1 or F2 or …)”] and maps every FOM to the comparisons in
which it appears.  The lists are split into the mandatory `P` part and the
alternative `F` part.
"""

import ast

from typing import Mapping, Literal, Sequence, Any, Iterable


# ----------------------------------------------------------------------------
# Type Aliases
# ----------------------------------------------------------------------------

FOMName = str
BinName = str
ComparisonTxt = str

# section label
PF = Literal["P", "F"]

# Result structure   {fom: {bin: {"P": [...], "F": [...]}}}
SpecDict = dict[FOMName, dict[BinName, dict[PF, list[ComparisonTxt]]]]

# FOM netlist structure accepted by callers
FOMNetlist = Mapping[int | str, Sequence[Mapping[str, Any]]]


# ----------------------------------------------------------------------------
# Small Helpers
# ----------------------------------------------------------------------------

def flatten_and(node: ast.AST) -> list[ast.AST]:
    """return a flat list of operands from an And-chain"""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And):
        out = []
        for v in node.values:
            out.extend(flatten_and(v))
        return out
    return [node]


def flatten_or(node: ast.AST) -> list[ast.AST]:
    """return a flat list of operands from an Or-chain"""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        out = []
        for v in node.values:
            out.extend(flatten_or(v))
        return out
    return [node]


class CompareCollector(ast.NodeVisitor):
    """keep all Compare nodes that contain one of the tracked FOMs"""

    def __init__(self, tracked: Iterable[FOMName]) -> None:
        self.tracked = set(tracked)
        self.found = {name: [] for name in tracked}

    def visit_Compare(self, node: ast.Compare) -> None:
        names = {n.id for n in ast.walk(node)
                 if isinstance(n, ast.Name) and n.id in self.tracked}
        if names:
            text = ast.unparse(node)
            for n in names:
                self.found[n].append(text)
        self.generic_visit(node)


def collect(
    node: ast.AST,
    tracked: Iterable[FOMName]
) -> dict[FOMName, list[ComparisonTxt]]:
    v = CompareCollector(tracked)
    v.visit(node)
    return v.found


def _get_all_fom_names(fom_netlist: FOMNetlist) -> list[FOMName]:
    """Get all fom names from fom netlist"""

    return [
        fom["name"]
        for _, fom_list in fom_netlist.items()
        for fom in fom_list
    ]


def parse_and_split_nodes(
    root: ast.AST
) -> tuple[list[ast.AST], list[ast.AST]]:
    """
    Split the parsed expression into two lists:

    • P_nodes – every operand that belongs to the outermost `and` chain.
    • F_nodes – every operand that is part of the first-level `or` chain
                nested inside that `and` chain.
    """

    P_nodes, F_nodes = [], []

    for part in flatten_and(root):
        if isinstance(part, ast.BoolOp) and isinstance(part.op, ast.Or):
            F_nodes.extend(flatten_or(part))
        else:
            P_nodes.append(part)

    return P_nodes, F_nodes


# ----------------------------------------------------------------------------
# Main extracter
# ----------------------------------------------------------------------------

def extract_specs(
    bins: Mapping[BinName, str],
    fom_netlist: FOMNetlist
) -> SpecDict:
    """
    Analyse every *bin expression* and return all comparison specs,
    grouped by FOM name, bin, and by section **P** or **F**.

    Parameters
    ----------
    bins:
        Key is a *bin* name, value is the Boolean expression that defines
        the acceptance criteria for that bin.  The grammar that matters
        to us is:

            expr ::=  P1 and P2 and … and (F1 or F2 or …)

        •  Pi, Fj are *arbitrary* sub-expressions that may themselves
           contain additional parentheses or nested `and` operators.
        •  Inside those sub-expressions, comparisons such as
           `fom_x < 5`, `3 <= fom_y` … are expected.
        •  Only the keyword forms `and` / `or` are supported
          (no `&` or `|`).

    fom_netlist:
        Data structure that holds all FOM definitions. Each dictionary
        inside the list must have at least the key `"name"`; that value
        is what will appear in the parsed expressions.

    Returns
    -------
    SpecDict
        Nested dictionary

            {fom_name:
                {bin_name:
                    {"P": [comparison strings …],
                     "F": [comparison strings …]}}}

        If a FOM does not show up in a particular bin/expression the
        corresponding list remains empty.

    Algorithm
    ---------
    1. Extract the *universe* of FOM names from `fom_netlist`.
    2. For each bin expression:
       a.  Parse it with `ast.parse` in *eval* mode to get an AST.
       b.  Split that AST into two sets of nodes:
           • `P_nodes`  – every operand of the outermost `and` chain
           • `F_nodes`  – every operand of the first-level `or` chain
             that is nested inside that `and` chain
       c.  For every node in those two sets run `CompareCollector`
           which walks its subtree and records every `ast.Compare`
           mentioning one of the tracked FOM names.
       d.  Append the textual comparison (via `ast.unparse`) to the
           right spot in the result dictionary – either section `"P"`
           or `"F"`, under the current bin and FOM.
    3. Return the filled dictionary.

    The function performs *static* analysis only – no expression is ever
    evaluated at runtime – therefore it is immune to side-effects or
    undefined variables in the input text.
    """

    fom_names = _get_all_fom_names(fom_netlist)

    result = {
        f: {bin: {"P": [], "F": []} for bin, _ in bins.items()}
        for f in fom_names
    }

    for bin, expr in bins.items():

        root = ast.parse(expr, mode="eval").body
        P_nodes, F_nodes = parse_and_split_nodes(root)

        # Collect comparisons inside P-part
        for n in P_nodes:
            for f, lst in collect(n, fom_names).items():
                result[f][bin]["P"].extend(lst)

        # Collect comparisons inside F-part
        for n in F_nodes:
            for f, lst in collect(n, fom_names).items():
                result[f][bin]["F"].extend(lst)

    return result
