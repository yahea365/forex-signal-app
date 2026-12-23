import pytest
from fastapi import HTTPException

from app.data.free_public_api import _authorize


def test_free_public_api_accepts_bearer_and_raw_api_tokens(monkeypatch):
    token = "a" * 64
    monkeypatch.setenv("IMI_API_TOKEN", token)

    _authorize("Bearer " + token)
    _authorize(token)
    _authorize("bearer " + token)


@pytest.mark.parametrize("supplied", [None, "", "Bearer wrong", "wrong"])
def test_free_public_api_rejects_missing_or_invalid_tokens(monkeypatch, supplied):
    monkeypatch.setenv("IMI_API_TOKEN", "b" * 64)

    with pytest.raises(HTTPException) as exc:
        _authorize(supplied)

    assert exc.value.status_code == 401


def test_free_public_api_rejects_short_server_token(monkeypatch):
    monkeypatch.setenv("IMI_API_TOKEN", "short")

    with pytest.raises(HTTPException) as exc:
        _authorize("Bearer short")

    assert exc.value.status_code == 401
