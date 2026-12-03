"""Reliable host-app wiring for the legacy Step 3 router dependencies.

The original Step 3 router declared anonymous ``Depends(lambda: None)`` markers.
FastAPI captures those callable objects when the module is imported, so assigning
module globals later cannot replace the dependencies. This adapter binds those
captured markers through FastAPI's supported ``dependency_overrides`` mechanism.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.step3.api import mount_step3

Dependency = Callable[..., Any]
STEP3_PREFIX = "/api/v1/step3"


def _walk_dependencies(dependant: Any) -> Iterator[Any]:
    """Yield a route's complete dependency tree, including nested dependencies."""
    for child in dependant.dependencies:
        yield child
        yield from _walk_dependencies(child)


def mount_step3_on_host(
    application: FastAPI,
    *,
    database_dependency: Dependency,
    actor_dependency: Dependency,
) -> None:
    """Mount Step 3 exactly once and bind its ``db``/``actor`` markers.

    ``dependency_overrides`` is FastAPI's normal integration point, so host test
    suites can replace either dependency in the usual way. The route signature
    parameter names are checked explicitly; unknown anonymous markers fail fast
    rather than silently leaving a dependency unresolved.
    """
    if any(
        isinstance(route, APIRoute) and route.path.startswith(STEP3_PREFIX)
        for route in application.routes
    ):
        raise RuntimeError("Step 3 routes are already mounted on this application")

    mount_step3(
        application,
        database_dependency=database_dependency,
        actor_dependency=actor_dependency,
    )

    bindings = {"db": database_dependency, "actor": actor_dependency}
    found: set[str] = set()
    for route in application.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(STEP3_PREFIX):
            continue
        for dependency in _walk_dependencies(route.dependant):
            call = dependency.call
            if getattr(call, "__name__", None) != "<lambda>":
                continue
            parameter_name = dependency.name
            target = bindings.get(parameter_name)
            if target is None:
                raise RuntimeError(
                    "Unrecognized Step 3 placeholder dependency "
                    f"{parameter_name!r} in {route.path}"
                )
            application.dependency_overrides[call] = target
            found.add(parameter_name)

    missing = set(bindings) - found
    if missing:
        raise RuntimeError(
            "Step 3 router did not expose expected dependency markers: "
            + ", ".join(sorted(missing))
        )
