"""Shared application tests for the two implementations in lookup.py."""

from lookup import nearest, vectorized


def test_distances_and_first_equal_match():
    assert nearest([1, 2], [[4, 5], [1, 2]]) == 1
    assert vectorized([1, 2], [[4, 5], [1, 2]]) == 1
    assert nearest([3, 2], [[3, 4], [3, 0]]) == 0
    assert vectorized([3, 2], [[3, 4], [3, 0]]) == 0
