"""An incomplete comparison can still disprove a declared source bound."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from librsi.exchange.conditions import Local, fit

from .test_exchange_field import source as source


def test_obvious_bound_violations_cannot_disappear_into_incomplete_controls(
    source: dict[str, Any],
) -> None:
    plan, training, validation = source["plan"], source["training"], source["validation"]
    trained = fit(plan, training)
    known = Local(method="known", feasible=True, net=10)
    unknown = Local(method="unknown", feasible=True, net=None)
    for changes in (
        dict(benefit=-91, alternatives=(known, unknown)),
        dict(benefit=-101, failures=1),
        dict(benefit=101, failures=1),
    ):
        # This is the held branch. An incomplete result here used to leave a
        # transferable rule even when the assumed ±100 range was impossible.
        for rows in (training, validation):
            first = replace(rows[0], **changes)
            assert first.increment is None
            assert abs(first.increment_ceiling) == 101
            with pytest.raises(ValueError, match="exceeds"):
                if rows is training:
                    fit(plan, [first, *rows[1:]])
                else:
                    trained.validate([first, *rows[1:]])
    # A high ceiling does not establish a high increment without all controls.
    for benefit in (-90, 111):
        first = replace(validation[0], benefit=benefit, alternatives=(known, unknown))
        assert first.increment is None and first.increment_ceiling == benefit - 10
        result = trained.validate([first, *validation[1:]])
        assert result.validation.splits[0].outside.unmeasured == 1
