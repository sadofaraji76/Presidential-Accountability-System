"""Step 3 API tests: host dependencies are wired and routes are mounted once."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.step3.api import router
from app.step3.hosting import mount_step3_on_host


def test_step3_routes_use_named_host_dependencies():
    """The router exposes actual host dependencies rather than lambda stubs."""
    assert router.routes
    for route in router.routes:
        for dependency in route.dependant.dependencies:
            assert getattr(dependency.call, "__name__", "") != "<lambda>"


def test_step3_mounts_and_does_not_duplicate():
    app = FastAPI()

    def db_dependency():
        yield object()

    def actor_dependency():
        return object()

    mount_step3_on_host(
        app, database_dependency=db_dependency, actor_dependency=actor_dependency
    )
    assert any(getattr(route, "path", "").startswith("/api/v1/step3") for route in app.routes)
    try:
        mount_step3_on_host(
            app, database_dependency=db_dependency, actor_dependency=actor_dependency
        )
    except RuntimeError as exc:
        assert "already mounted" in str(exc)
    else:
        raise AssertionError("duplicate Step 3 mounting must fail")
