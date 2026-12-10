"""Reliable host-app wiring for Step 3 dependencies."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.step3.api import mount_step3, router

Dependency = Callable[..., Any]
STEP3_PREFIX = "/api/v1/step3"


def _walk_dependencies(dependant: Any) -> Iterator[Any]:
    for child in dependant.dependencies:
        yield child
        yield from _walk_dependencies(child)


def mount_step3_on_host(
    application: FastAPI,
    *,
    database_dependency: Dependency,
    actor_dependency: Dependency,
) -> None:
    """Mount Step 3 once and bind its db/actor placeholder dependencies."""
    if getattr(application.state, "pas_step3_mounted", False):
        raise RuntimeError("Step 3 routes are already mounted on this application")

    bindings = {
        "db": database_dependency,
        "actor": actor_dependency,
    }
    found: set[str] = set()

    # Inspect the source router, not application.routes.
    # FastAPI 0.167.0 may expose included routers lazily.
    for route in router.routes:
        if not isinstance(route, APIRoute):
            continue

        for dependency in _walk_dependencies(route.dependant):
            call = dependency.call
            parameter_name = dependency.name
            target = bindings.get(parameter_name)

            if target is None:
                if getattr(call, "__name__", None) == "<lambda>":
                    raise RuntimeError(
                        "Unrecognized Step 3 placeholder dependency "
                        f"{parameter_name!r} in {route.path}"
                    )
                continue

            application.dependency_overrides[call] = target
            found.add(parameter_name)

    missing = set(bindings) - found
    if missing:
        raise RuntimeError(
            "Step 3 router did not expose expected dependency markers: "
            + ", ".join(sorted(missing))
        )

    mount_step3(
        application,
        database_dependency=database_dependency,
        actor_dependency=actor_dependency,
        prefix=STEP3_PREFIX,
    )
