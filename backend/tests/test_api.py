import json

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import Settings
from app.main import LoginRequest, app, favicon, home, login
from app.security.auth import hash_password, require_user


def test_login_and_protected_session(monkeypatch):
    import app.core.config as config_module
    import app.main as main_module
    import app.security.auth as auth_module
    settings = Settings(sigma_username="usuario-demo", sigma_password_hash=hash_password("clave-de-prueba"), sigma_session_secret="test-secret", _env_file=None)
    monkeypatch.setattr(config_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_module, "get_settings", lambda: settings)
    with pytest.raises(HTTPException) as denied:
        complete(login(LoginRequest(username="usuario-demo", password="incorrecta")))
    assert denied.value.status_code == 401
    result = complete(login(LoginRequest(username="usuario-demo", password="clave-de-prueba")))
    assert result["message"] == "Alexander Sabogal ingresó"
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=result["access_token"])
    assert complete(require_user(credentials)) == "usuario-demo"
    with pytest.raises(HTTPException):
        complete(require_user(None))
    with pytest.raises(HTTPException) as malformed:
        complete(require_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials="malformed.token")))
    assert malformed.value.status_code == 401


def test_retired_agent_routes_are_not_published():
    paths = app.openapi()["paths"]
    for name in ("classify", "deadlines", "quality", "analytics"):
        assert f"/api/v1/agents/{name}" not in paths
    assert "/api/v1/agent05/dashboard" in paths


def complete(coroutine):
    """Run a coroutine with no suspension points in this limited test host."""
    with pytest.raises(StopIteration) as finished:
        coroutine.send(None)
    return finished.value.value


def test_backend_home_opens_documentation():
    response = complete(home())
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
    assert complete(favicon()).status_code == 204


def test_coworker_has_individual_login(monkeypatch, tmp_path):
    import app.main as main_module
    import app.security.auth as auth_module

    accounts = tmp_path / "users.json"
    accounts.write_text(json.dumps({"colega-123": {"name": "Colega Ejemplo", "password_hash": hash_password("clave-larga-de-prueba")}}), encoding="utf-8")
    settings = Settings(sigma_username="", sigma_password_hash="", sigma_session_secret="test-secret", sigma_users_file=str(accounts), _env_file=None)
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_module, "get_settings", lambda: settings)
    result = complete(login(LoginRequest(username="colega-123", password="clave-larga-de-prueba")))
    assert result["name"] == "Colega Ejemplo"
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=result["access_token"])
    assert complete(require_user(credentials)) == "colega-123"
