"""Bounded JSON-value comparison without Python bool/float coercion.

Use ``json.loads(..., parse_float=Decimal)`` before comparing.  Numeric JSON
values compare by exact decimal value, while booleans remain a separate type.
This does not assert equality of serialized bytes or a PostgreSQL transaction.
"""
from decimal import Decimal
import json


def json_values_equal(left, right):
    if isinstance(left, float) or isinstance(right, float):
        return False
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is bool and type(right) is bool and left == right
    numeric = (int, Decimal)
    if isinstance(left, numeric) or isinstance(right, numeric):
        return (isinstance(left, numeric) and isinstance(right, numeric)
                and Decimal(left).is_finite() and Decimal(right).is_finite()
                and Decimal(left) == Decimal(right))
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(json_values_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(json_values_equal(a, b) for a, b in zip(left, right))
    return left == right


def diagnostic_json_bytes(value):
    """Encode parsed JSON exactly and deterministically, preserving scale.

    This is a bounded diagnostic encoding, not a publication identity.
    """
    if value is None: return b'null'
    if type(value) is bool: return b'true' if value else b'false'
    if isinstance(value, (int, Decimal)):
        d = Decimal(value)
        if (not d.is_finite() or abs(d.as_tuple().exponent) > 10000
                or (d and abs(d.adjusted()) > 10000)):
            raise ValueError('Invalid numeric value')
        return format(d, 'f').encode()
    if isinstance(value, str): return json.dumps(value, ensure_ascii=False).encode()
    if isinstance(value, list): return b'[' + b','.join(diagnostic_json_bytes(v) for v in value) + b']'
    if isinstance(value, dict):
        if any(not isinstance(k, str) for k in value): raise ValueError('Non-string JSON key')
        return b'{' + b','.join(diagnostic_json_bytes(k) + b':' + diagnostic_json_bytes(value[k])
                                for k in sorted(value)) + b'}'
    raise ValueError('Unexpected JSON type')

