import time

from common.uuid7 import uuid7


def test_is_version_7_with_rfc_variant():
    value = uuid7()
    assert value.version == 7
    assert value.variant == "specified in RFC 4122"


def test_ids_sort_by_creation_time():
    first = uuid7()
    time.sleep(0.003)
    second = uuid7()
    assert first < second


def test_ids_are_unique():
    assert len({uuid7() for _ in range(5000)}) == 5000
