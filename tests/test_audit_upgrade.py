"""Reconcile isolated upgrade observations independently of the runtime."""

import pytest

from docs.implementation.audit import review_upgrade as review


def test_installed_upgrade_keeps_prior_receipts_and_accounting() -> None:
    report = review.validate(review.read())
    assert report["cases"] == 38
    assert report["resolutions"] == 5
    assert report["versions"] == ["3.12.14", "3.13.5", "3.14.10"]
    assert report["decisions"] == ["verified", "rolled-back"]
    assert report["discovery"] == dict(
        unit="integer comparisons", count=4, baseline=53.75, candidate=17
    )


@pytest.mark.parametrize("field", ["rollbacks", "active", "receipt", "applications"])
def test_upgrade_rejects_missing_or_repeated_effects(field: str) -> None:
    history = review.read()["upgrade"]
    timeout = history["reader"]["cases"][1]
    timeout[field] = {
        "rollbacks": 0,
        "active": history["writer"]["cases"][1]["applied"],
        "receipt": history["writer"]["cases"][0]["receipt"],
        "applications": 2,
    }[field]
    with pytest.raises(ValueError, match="verification"):
        review.recovery(history)


def test_cannot_hide_a_lost_price_panel_or_bad_restore() -> None:
    data = review.read()
    del data["price"]["price"]["314"]["accounts"]["312"]
    with pytest.raises(ValueError, match="prices"):
        review.validate(data)
    data = review.read()
    data["exchange-runtime"]["temporary_kit"]["measurements"][1]["restored"] = False
    with pytest.raises(ValueError, match="kit"):
        review.validate(data)


def test_missing_fixture_correction_cannot_change_the_selection() -> None:
    data = review.read()
    data["rejected"]["command"] = data["rejected"]["command"][:-1]
    with pytest.raises(ValueError, match="fixture correction"):
        review.validate(data)
