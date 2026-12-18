"""OPC UA data types: validation of values typed by a person, JSON conversion of values
read from a server, and StatusCode names.

Shared by the server (its variables use the types in ``SERVER_TYPES``) and the client
(writes to any scalar or array of a built-in type).
"""

from __future__ import annotations

import base64
import dataclasses
import enum
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Literal, get_args

from asyncua import ua
from asyncua.ua.status_codes import code_to_name_doc

ServerDataType = Literal[
    "Boolean", "Int16", "Int32", "UInt16", "UInt32", "Float", "Double", "String", "DateTime"
]
SERVER_TYPES: tuple[str, ...] = get_args(ServerDataType)
NUMERIC_TYPES = frozenset({"Int16", "Int32", "UInt16", "UInt32", "Float", "Double"})

INT_RANGES: dict[ua.VariantType, tuple[int, int]] = {
    ua.VariantType.SByte: (-(2**7), 2**7 - 1),
    ua.VariantType.Byte: (0, 2**8 - 1),
    ua.VariantType.Int16: (-(2**15), 2**15 - 1),
    ua.VariantType.UInt16: (0, 2**16 - 1),
    ua.VariantType.Int32: (-(2**31), 2**31 - 1),
    ua.VariantType.UInt32: (0, 2**32 - 1),
    ua.VariantType.Int64: (-(2**63), 2**63 - 1),
    ua.VariantType.UInt64: (0, 2**64 - 1),
}
FLOAT_MAX = 3.4028234663852886e38

_TRUE = {"true", "1", "on", "yes", "verdadero", "si", "sí"}
_FALSE = {"false", "0", "off", "no", "falso"}


def variant_type(data_type: str) -> ua.VariantType:
    return ua.VariantType[data_type]


def default_value(data_type: str) -> Any:
    if data_type == "Boolean":
        return False
    if data_type in ("Float", "Double"):
        return 0.0
    if data_type == "String":
        return ""
    if data_type == "DateTime":
        return iso(datetime(2000, 1, 1, tzinfo=timezone.utc))
    return 0


def coerce(value: Any, vtype: ua.VariantType) -> Any:
    """``value`` (JSON, or text typed in the UI) as the Python value asyncua encodes as
    ``vtype``. Raises ValueError with a message for the person who typed it."""
    if vtype == ua.VariantType.Boolean:
        if isinstance(value, bool):
            return value
        if isinstance(value, int | float) and value in (0, 1):
            return bool(value)
        if isinstance(value, str) and value.strip().lower() in _TRUE | _FALSE:
            return value.strip().lower() in _TRUE
        raise ValueError(f"{value!r} is not a Boolean (true/false)")
    if vtype in INT_RANGES:
        number = _integer(value)
        lo, hi = INT_RANGES[vtype]
        if not lo <= number <= hi:
            raise ValueError(f"{number} is out of range for {vtype.name} ({lo} to {hi})")
        return number
    if vtype in (ua.VariantType.Float, ua.VariantType.Double):
        real = _real(value)
        if vtype == ua.VariantType.Float and math.isfinite(real) and abs(real) > FLOAT_MAX:
            raise ValueError(f"{real} is out of range for Float")
        return real
    if vtype in (ua.VariantType.String, ua.VariantType.XmlElement):
        if isinstance(value, str):
            return value
        if isinstance(value, bool | int | float):
            return str(value)
        raise ValueError(f"{value!r} is not a String")
    if vtype == ua.VariantType.DateTime:
        return parse_datetime(value)
    if vtype == ua.VariantType.ByteString:
        if isinstance(value, str):
            try:
                return bytes.fromhex(value.replace(" ", ""))
            except ValueError:
                raise ValueError(f"{value!r} is not hexadecimal bytes") from None
        raise ValueError(f"{value!r} is not hexadecimal bytes")
    if vtype == ua.VariantType.LocalizedText:
        return ua.LocalizedText(coerce(value, ua.VariantType.String))
    if vtype == ua.VariantType.Guid:
        try:
            return uuid.UUID(str(value))
        except ValueError:
            raise ValueError(f"{value!r} is not a Guid") from None
    raise ValueError(f"writing {vtype.name} values is not supported")


def coerce_any(value: Any, vtype: ua.VariantType, array: bool) -> Any:
    """Like ``coerce``, for a scalar or (``array``) a list of values."""
    if not array:
        return coerce(value, vtype)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("[") and text.endswith("]"):
            text = text[1:-1]
        value = [part.strip() for part in text.split(",")] if text else []
    if not isinstance(value, list):
        raise ValueError("an array value is expected, e.g. [1, 2, 3]")
    out = []
    for i, item in enumerate(value):
        try:
            out.append(coerce(item, vtype))
        except ValueError as exc:
            raise ValueError(f"element {i}: {exc}") from None
    return out


def _integer(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{value!r} is not an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        raise ValueError(f"{value!r} is not an integer")
    if isinstance(value, str):
        text = value.strip().replace("_", "")
        try:
            return int(text, 0)
        except ValueError:
            pass
        try:
            real = float(text)
        except ValueError:
            raise ValueError(f"{value!r} is not an integer") from None
        if real.is_integer():
            return int(real)
    raise ValueError(f"{value!r} is not an integer")


def _real(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{value!r} is not a number")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", "."))
        except ValueError:
            pass
    raise ValueError(f"{value!r} is not a number")


def parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(f"{value!r} is not an ISO 8601 date and time") from None
    else:
        raise ValueError(f"{value!r} is not an ISO 8601 date and time")
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    """UTC, milliseconds, ``Z``: what the UI shows and converts to local time."""
    if dt is None:
        return None
    dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def to_json(value: Any) -> Any:
    """Any value asyncua decodes, as JSON: numbers and text as they are, the rest in a
    readable form (NodeIds as strings, bytes in hex, structures as objects)."""
    if isinstance(value, enum.Enum):  # before int: asyncua's enums are IntEnums
        return value.name
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, datetime):
        return iso(value)
    if isinstance(value, bytes | bytearray):
        return bytes(value).hex(" ").upper()
    if isinstance(value, list | tuple):
        return [to_json(v) for v in value]
    if isinstance(value, ua.LocalizedText):
        return value.Text
    if isinstance(value, ua.QualifiedName):
        return value.to_string()
    if isinstance(value, ua.NodeId):
        return value.to_string()
    if isinstance(value, ua.StatusCode):
        return status_name(value.value)
    if isinstance(value, ua.Variant):
        return to_json(value.Value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_json(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, ua.ExtensionObject):
        body = value.Body or b""
        return {"TypeId": value.TypeId.to_string(), "Body": base64.b64encode(body).decode()}
    return str(value)


def _name_and_doc(code: int) -> tuple[str, str]:
    # The low 16 bits are flags (overflow, limits...); the name is in the high 16.
    known = code_to_name_doc.get(code & 0xFFFF0000)
    return known if known else (f"0x{code:08X}", "Unknown StatusCode")


def status_name(code: int) -> str:
    return _name_and_doc(code)[0]


def status_info(code: int) -> dict[str, Any]:
    """StatusCode as the UI shows it: a chip with the name, the description in a
    tooltip. The severity is in the two highest bits (Part 4, 7.39)."""
    name, doc = _name_and_doc(code)
    severity = {0: "good", 1: "uncertain"}.get(code >> 30, "bad")
    return {"code": code, "name": name, "doc": doc, "severity": severity}


def node_class_name(value: Any) -> str:
    try:
        return ua.NodeClass(value).name
    except ValueError:
        return str(value)


def access_level_names(mask: int) -> list[str]:
    return [bit.name for bit in ua.AccessLevel if mask & (1 << bit.value)]
