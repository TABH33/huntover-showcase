"""Builds a FastAPI dependency chain by hand, for background jobs that run outside a request."""

import inspect
from collections.abc import Callable
from typing import Annotated, Any, get_args, get_origin

from fastapi.params import Depends
from sqlmodel import Session

from app.api.identity import provide_current_user_id
from app.db.session import open_session


def resolve_dependency(provider: Callable[..., Any], session: Session, user_id: int) -> Any:
    fixed: dict[Callable[..., Any], Any] = {
        open_session: session,
        provide_current_user_id: user_id,
    }
    return build(provider, fixed)


def build(provider: Callable[..., Any], built: dict[Callable[..., Any], Any]) -> Any:
    if provider not in built:
        arguments = {
            name: build(depends.dependency, built)
            for name, parameter in inspect.signature(provider, eval_str=True).parameters.items()
            if (depends := find_depends(parameter.annotation)) is not None
        }
        built[provider] = provider(**arguments)
    return built[provider]


def find_depends(annotation: object) -> Depends | None:
    if get_origin(annotation) is not Annotated:
        return None
    return next((item for item in get_args(annotation)[1:] if isinstance(item, Depends)), None)
