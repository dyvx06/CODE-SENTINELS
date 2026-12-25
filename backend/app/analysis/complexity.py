"""Per-function metrics from the syntax tree. Time and space are estimates, not proofs."""

import re
from dataclasses import dataclass

from tree_sitter import Node

from .language import FUNCTIONS, parse, walk

BRANCHES = {
    "python": {"if_statement", "elif_clause", "for_statement", "while_statement", "except_clause",
               "conditional_expression", "boolean_operator", "case_clause", "for_in_clause", "if_clause"},
    "javascript": {"if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
                   "catch_clause", "ternary_expression", "switch_case"},
}
LOOPS = {
    "python": {"for_statement", "while_statement", "for_in_clause"},
    "javascript": {"for_statement", "for_in_statement", "while_statement", "do_statement"},
}
CALLS = {"python": "call", "javascript": "call_expression"}
COMPREHENSIONS = {"list_comprehension", "set_comprehension", "dictionary_comprehension", "generator_expression"}
PY_LINEAR = {"sum", "min", "max", "any", "all", "list", "set", "tuple", "sorted", "reversed", "enumerate"}
JS_CALLBACK_LOOPS = {"forEach", "map", "filter", "reduce", "some", "every", "find", "findIndex", "flatMap"}
GROWS = {"append", "add", "extend", "insert", "push", "unshift", "set"}
COPIES = {"list", "set", "tuple", "sorted", "dict", "map", "filter", "slice", "concat", "flatMap"}
HALVING = re.compile(r"//\s*2\b|>>\s*1\b|/\s*2\b|\*=\s*2\b")
CONSTANT_RANGE = re.compile(r"range\([\d\s,]+\)$")


@dataclass
class FunctionMetrics:
    name: str
    line: int
    lines: int
    cyclomatic: int
    loop_depth: int
    time: str
    space: str


def _text(node: Node | None) -> str:
    return node.text.decode() if node else ""


def _callee(node: Node) -> str:
    return _text(node.child_by_field_name("function")).rsplit(".", 1)[-1]


def _big_o(power: int, log: int) -> str:
    parts = ([f"n^{power}" if power > 1 else "n"] if power else []) + (["log n"] if log else [])
    return f"O({' '.join(parts) or '1'})"


class _Function:
    def __init__(self, language: str, node: Node):
        self.language, self.node = language, node
        self.name = _text(node.child_by_field_name("name"))
        self.branches = self.loop_depth = 0
        self.cost = (0, 0)  # highest (power of n, log factor) reached anywhere
        self.space = 0
        self.self_calls: list[Node] = []
        for child in node.child_by_field_name("body").children:
            self._visit(child, (0, 0), 0)

    def _visit(self, node: Node, cost: tuple[int, int], loops: int):
        kind = node.type
        if kind in FUNCTIONS[self.language]:
            return  # nested functions are measured on their own
        if kind in BRANCHES[self.language] or (
            kind == "binary_expression" and _text(node.child_by_field_name("operator")) in {"&&", "||", "??"}
        ):
            self.branches += 1

        if kind in COMPREHENSIONS:
            clauses = [c for c in node.children if c.type == "for_in_clause"]
            for clause in clauses:
                self.branches += 1
                if not self._constant(clause):
                    cost, loops = (cost[0] + 1, cost[1]), loops + 1
            self._reach(cost, loops)
            if kind != "generator_expression":
                self.space = max(self.space, cost[0])
            for child in node.children:
                for part in child.children if child.type == "for_in_clause" else [child]:
                    self._visit(part, cost, loops)
            return

        if kind in LOOPS[self.language]:
            loops += 1
            if kind == "while_statement" and HALVING.search(_text(node)):
                cost = (cost[0], cost[1] + 1)
            elif not self._constant(node):
                cost = (cost[0] + 1, cost[1])
            self._reach(cost, loops)
        elif kind == CALLS[self.language]:
            cost, loops = self._call(node, cost, loops)

        for child in node.children:
            self._visit(child, cost, loops)

    def _constant(self, loop: Node) -> bool:
        return bool(CONSTANT_RANGE.match(_text(loop.child_by_field_name("right"))))

    def _reach(self, cost: tuple[int, int], loops: int):
        self.cost = max(self.cost, cost)
        self.loop_depth = max(self.loop_depth, loops)

    def _call(self, node: Node, cost: tuple[int, int], loops: int) -> tuple[tuple[int, int], int]:
        name, function = _callee(node), node.child_by_field_name("function")
        arguments = node.child_by_field_name("arguments")
        count = arguments.named_child_count if arguments else 0
        if name == self.name:
            self.self_calls.append(node)
        elif name in GROWS and function.type != "identifier":
            self.space = max(self.space, cost[0])
        elif name in COPIES and count:
            self.space = max(self.space, 1)

        if self.language == "python":
            if name in {"sorted", "sort"}:
                self._reach((cost[0] + 1, cost[1] + 1), loops)
            elif name in PY_LINEAR and count == 1 and arguments.type == "argument_list":
                self._reach((cost[0] + 1, cost[1]), loops)
        elif name == "sort":
            self._reach((cost[0] + 1, cost[1] + 1), loops)
        elif name in JS_CALLBACK_LOOPS and function.type == "member_expression":
            cost, loops = (cost[0] + 1, cost[1]), loops + 1
            self._reach(cost, loops)
        return cost, loops

    def estimate(self) -> tuple[str, str]:
        power, log = self.cost
        if not self.self_calls:
            return _big_o(power, log), _big_o(self.space, 0)

        def statement(node: Node) -> int:
            while not node.type.endswith("statement"):
                node = node.parent
            return node.id

        shrinking = [c for c in self.self_calls if "-" in _text(c.child_by_field_name("arguments"))]
        if len(shrinking) > len({statement(c) for c in shrinking}):
            return "O(2^n)", _big_o(max(self.space, 1), 0)
        halves = bool(HALVING.search(_text(self.node)))
        splits = len(self.self_calls) > 1 and power
        if halves or splits:
            return _big_o(power, 1), _big_o(self.space, 0 if self.space else 1)
        return _big_o(power + 1, log), _big_o(max(self.space, 1), 0)


def measure(language: str, code: str) -> list[FunctionMetrics]:
    result = []
    for node in walk(parse(language, code)):
        if node.type not in FUNCTIONS[language]:
            continue
        function = _Function(language, node)
        time, space = function.estimate()
        result.append(FunctionMetrics(
            name=function.name, line=node.start_point.row + 1,
            lines=node.end_point.row - node.start_point.row + 1,
            cyclomatic=1 + function.branches, loop_depth=function.loop_depth, time=time, space=space,
        ))
    return result
