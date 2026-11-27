import ast
import json
import operator
import re
from datetime import date
from urllib.parse import urlencode
from urllib.request import urlopen


def _terms(text):
    return {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 1
    }


def csv_lookup(query, documents):
    query_terms = _terms(query)
    best_match = None
    best_score = 0

    for document in documents:
        if not document["name"].lower().endswith(".csv"):
            continue

        for line in document["text"].splitlines():
            try:
                row = ast.literal_eval(line)
            except (ValueError, SyntaxError):
                continue

            if not isinstance(row, dict):
                continue

            # Match against row values so generic words like "price" don't
            # select an arbitrary catalogue item.
            value_text = " ".join(str(value) for value in row.values())
            score = len(query_terms & _terms(value_text))

            if score > best_score:
                best_score = score
                best_match = {
                    "source": document["name"],
                    "row": row,
                }

    return best_match if best_score >= 2 else None


_OPERATIONS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def _calculate_node(node):
    if isinstance(node, ast.Expression):
        return _calculate_node(node.body)

    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value

    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATIONS:
        left = _calculate_node(node.left)
        right = _calculate_node(node.right)
        return _OPERATIONS[type(node.op)](left, right)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _calculate_node(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value

    raise ValueError("Only basic arithmetic expressions are allowed.")


def calculator(expression):
    tree = ast.parse(expression, mode="eval")
    return _calculate_node(tree)


def current_date():
    return date.today().isoformat()


def public_weather(latitude, longitude):
    parameters = urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
    })
    url = f"https://api.open-meteo.com/v1/forecast?{parameters}"

    with urlopen(url, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data.get("current", {})


TOOL_REGISTRY = {
    "csv_lookup": {
        "description": "Find a matching row in a supplied CSV document.",
        "function": csv_lookup,
    },
    "calculator": {
        "description": "Evaluate basic arithmetic expressions safely.",
        "function": calculator,
    },
    "public_weather": {
        "description": "Get current weather by latitude and longitude.",
        "function": public_weather,
    },
    "current_date": {
        "description": "Return today's local date.",
        "function": current_date,
    },
}