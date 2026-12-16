"""Audit actors and emergency records must never carry a raw phone number."""
from app.api.v1 import channels


def test_pseudonym_hides_number_and_is_stable() -> None:
    a = channels._pseudonym("+255712345678")
    assert "255712345678" not in a
    assert a == channels._pseudonym("255712345678")  # same person, same handle
    assert a != channels._pseudonym("+255712345679")
    assert a.startswith("p-") and len(a) == 14


def test_webhook_secret_rejects_wrong_and_empty() -> None:
    import pytest
    from fastapi import HTTPException

    for bad in (None, "", "wrong-secret"):
        with pytest.raises(HTTPException):
            channels._check_webhook_secret(bad)
