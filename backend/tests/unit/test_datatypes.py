import math
from datetime import datetime, timedelta, timezone

import pytest
from asyncua import ua

from opc_studio.datatypes import (
    access_level_names,
    coerce,
    coerce_any,
    iso,
    status_info,
    to_json,
)

V = ua.VariantType


@pytest.mark.parametrize(
    ("raw", "vtype", "expected"),
    [
        (True, V.Boolean, True),
        ("false", V.Boolean, False),
        ("1", V.Boolean, True),
        (0, V.Boolean, False),
        ("-32768", V.Int16, -32768),
        (32767, V.Int16, 32767),
        ("0x10", V.UInt16, 16),
        ("65535", V.UInt16, 65535),
        (12.0, V.Int32, 12),
        ("4294967295", V.UInt32, 4294967295),
        ("1.5", V.Float, 1.5),
        ("2,25", V.Double, 2.25),
        (3, V.Double, 3.0),
        (42, V.String, "42"),
        ("hola", V.String, "hola"),
        ("01 ff", V.ByteString, b"\x01\xff"),
    ],
)
def test_coerce_accepts(raw: object, vtype: ua.VariantType, expected: object) -> None:
    assert coerce(raw, vtype) == expected


@pytest.mark.parametrize(
    ("raw", "vtype", "message"),
    [
        ("maybe", V.Boolean, "not a Boolean"),
        (2, V.Boolean, "not a Boolean"),
        (32768, V.Int16, r"out of range for Int16 \(-32768 to 32767\)"),
        (-1, V.UInt16, "out of range for UInt16"),
        (4294967296, V.UInt32, "out of range"),
        (1.5, V.Int32, "not an integer"),
        (True, V.Int32, "not an integer"),
        ("abc", V.Double, "not a number"),
        (3.5e38, V.Float, "out of range for Float"),
        ("2026-13-01", V.DateTime, "ISO 8601"),
        ({"a": 1}, V.String, "not a String"),
    ],
)
def test_coerce_rejects(raw: object, vtype: ua.VariantType, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        coerce(raw, vtype)


def test_datetime_is_utc() -> None:
    assert coerce("2026-12-18T10:00:00Z", V.DateTime) == datetime(
        2026, 12, 18, 10, tzinfo=timezone.utc
    )
    # An offset is converted, a naive time is taken as UTC.
    assert coerce("2026-12-18T04:00:00-06:00", V.DateTime).hour == 10
    assert coerce("2026-12-18T10:00:00", V.DateTime).tzinfo == timezone.utc


def test_arrays() -> None:
    assert coerce_any("[1, 2, 3]", V.Int16, array=True) == [1, 2, 3]
    assert coerce_any([True, "false"], V.Boolean, array=True) == [True, False]
    assert coerce_any("", V.Int16, array=True) == []
    with pytest.raises(ValueError, match="element 1"):
        coerce_any([1, 70000], V.Int16, array=True)


def test_iso_has_milliseconds_and_z() -> None:
    dt = datetime(2026, 1, 2, 3, 4, 5, 678900, tzinfo=timezone.utc)
    assert iso(dt) == "2026-01-02T03:04:05.678Z"
    assert iso(dt.replace(tzinfo=None)) == "2026-01-02T03:04:05.678Z"
    assert iso(dt.astimezone(timezone(timedelta(hours=-6)))) == "2026-01-02T03:04:05.678Z"
    assert iso(None) is None


def test_to_json() -> None:
    assert to_json(ua.LocalizedText("°C")) == "°C"
    assert to_json(ua.NodeId("Planta", 2)) == "ns=2;s=Planta"
    assert to_json(ua.QualifiedName("Temp", 2)) == "2:Temp"
    assert to_json(b"\x00\xab") == "00 AB"
    assert to_json(math.nan) == "NaN"
    assert to_json([1, ua.LocalizedText("x")]) == [1, "x"]
    assert to_json(ua.NodeClass.Variable) == "Variable"
    eu = to_json(ua.EUInformation(UnitId=1, DisplayName=ua.LocalizedText("bar")))
    assert eu["UnitId"] == 1
    assert eu["DisplayName"] == "bar"


def test_status_info() -> None:
    assert status_info(0) == {
        "code": 0,
        "name": "Good",
        "doc": "The operation succeeded.",
        "severity": "good",
    }
    bad = status_info(ua.StatusCodes.BadNodeIdUnknown)
    assert bad["name"] == "BadNodeIdUnknown"
    assert bad["severity"] == "bad"
    assert status_info(ua.StatusCodes.UncertainLastUsableValue)["severity"] == "uncertain"
    assert status_info(0x80FF0000)["name"] == "0x80FF0000"
    # Flag bits in the low word keep the name.
    assert status_info(0x00000400)["name"] == "Good"


def test_access_level_names() -> None:
    assert access_level_names(0b11) == ["CurrentRead", "CurrentWrite"]
    assert access_level_names(0) == []
