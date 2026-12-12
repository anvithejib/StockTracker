import json

from jsonschema import Draft202012Validator, FormatChecker

from .config import ROOT
from .http import require

spec = json.loads((ROOT / "docs/openapi.json").read_text(encoding="utf8"))


def validate(name, data):
    schema = spec["components"]["schemas"][name]
    require(
        isinstance(data, dict)
        and Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(data),
        "Check the required fields and their formats",
    )
    if "openingCash" in data:
        require(type(data["openingCash"]) is int, "Enter whole rupees")
    if "quantity" in data:
        require(type(data["quantity"]) is int, "Enter whole shares")
    return data
