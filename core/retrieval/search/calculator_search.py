import ast
import math
import operator
import re

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch


class CalculatorSearch(BaseSearch):
    NAMESPACE = "calculator"
    SOURCE_NAME = "calculator"

    def get_namespace(self):
        return self.NAMESPACE

    def get_source_name(self):
        return self.SOURCE_NAME

    def _search(self, query, top_k) -> list[Document]:
        expression = _clean_expression(query)
        value = _safe_eval(expression)
        result_text = _format_number(value)
        summary = f"Calculation result: {expression} = {result_text}"
        return [
            Document(
                document_id=f"calculator:{expression}={result_text}",
                contents=[
                    summary,
                    "This is a local deterministic calculation tool. It is useful for checking arithmetic or numeric sub-claims, but it is not public evidence for non-mathematical facts.",
                ],
                url="truthtrace://tool/calculator",
                title="Local calculator result",
                summary=summary,
                source_name=self.get_source_name(),
                locale="local",
                credibility=1.0,
                metadata={
                    "tool": self.get_namespace(),
                    "expression": expression,
                    "result": result_text,
                    "source_type": "local_tool",
                    "evidence_role": "calculation",
                },
            )
        ][: max(1, int(top_k or 1))]


ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
ALLOWED_FUNCTIONS = {
    "abs": abs,
    "ceil": math.ceil,
    "floor": math.floor,
    "round": round,
    "sqrt": math.sqrt,
}
ALLOWED_NAMES = {
    "pi": math.pi,
    "e": math.e,
}


def _clean_expression(query):
    expression = str(query or "").strip()
    expression = expression.replace("×", "*").replace("÷", "/").replace("^", "**")
    expression = expression.replace("％", "%")
    expression = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", expression)
    if not expression:
        raise ValueError("calculator query cannot be empty")
    return expression


def _safe_eval(expression):
    tree = ast.parse(expression, mode="eval")
    value = _eval_node(tree.body)
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return value
    raise ValueError("calculation did not produce a finite number")


def _eval_node(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(float(right)) > 12:
            raise ValueError("exponent is too large")
        return ALLOWED_BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in ALLOWED_UNARYOPS:
        return ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Name) and node.id in ALLOWED_NAMES:
        return ALLOWED_NAMES[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ALLOWED_FUNCTIONS:
        args = [_eval_node(arg) for arg in node.args]
        if len(args) > 2:
            raise ValueError("too many function arguments")
        return ALLOWED_FUNCTIONS[node.func.id](*args)
    raise ValueError("unsupported calculator expression")


def _format_number(value):
    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return f"{float(value):.12g}"
