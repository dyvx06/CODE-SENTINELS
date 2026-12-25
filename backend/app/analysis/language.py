import ast
from pathlib import PurePosixPath

import tree_sitter_javascript
import tree_sitter_python
from tree_sitter import Language, Node, Parser

LANGUAGES = {
    "python": Language(tree_sitter_python.language()),
    "javascript": Language(tree_sitter_javascript.language()),
}
EXTENSIONS = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript"}
FUNCTIONS = {
    "python": {"function_definition"},
    "javascript": {"function_declaration", "generator_function_declaration", "method_definition"},
}


def parse(language: str, code: str) -> Node:
    return Parser(LANGUAGES[language]).parse(code.encode()).root_node


def walk(node: Node):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def _errors(language: str, code: str) -> list[Node]:
    root = parse(language, code)
    return [n for n in walk(root) if n.is_error or n.is_missing] if root.has_error else []


def detect_language(filename: str, code: str) -> str | None:
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix:
        return EXTENSIONS.get(suffix)

    def unparsed(language: str) -> int:
        return sum(1 + n.end_byte - n.start_byte for n in _errors(language, code))

    return min(LANGUAGES, key=unparsed)


def syntax_error(language: str, code: str) -> tuple[int, str] | None:
    """The first syntax error as (line, message), or None. Never runs the code."""
    if language == "python":
        try:
            ast.parse(code)
        except SyntaxError as e:
            last = max(1, len(code.splitlines()))
            return min(max(e.lineno or 1, 1), last), e.msg
        return None
    errors = _errors(language, code)
    if not errors:
        return None
    return min(n.start_point.row for n in errors) + 1, "the code could not be parsed here"


def _lines(node: Node) -> tuple[int, int]:
    end = node.end_point
    # A node that ends at column 0 stops at the end of the previous line.
    return node.start_point.row + 1, end.row + (1 if end.column else 0)


def enclosing_block(language: str, code: str, line: int) -> tuple[int, int]:
    """First and last line of the outermost function around `line`, else its statement."""
    node = parse(language, code)
    while True:
        child = next((c for c in node.named_children if _lines(c)[0] <= line <= _lines(c)[1]), None)
        if child is None:
            return line, line
        inner = child.child_by_field_name("definition") or child
        if inner.type in FUNCTIONS[language] or not inner.type.startswith("class"):
            return _lines(child)
        body = inner.child_by_field_name("body")
        start, end = _lines(body)
        if not start <= line <= end:
            return line, line
        node = body


def top_level_name(language: str, code: str, line: int) -> str | None:
    """Name of the top-level function or class around `line`."""
    for child in parse(language, code).named_children:
        start, end = _lines(child)
        if start <= line <= end:
            name = (child.child_by_field_name("definition") or child).child_by_field_name("name")
            return name.text.decode() if name else None
    return None
