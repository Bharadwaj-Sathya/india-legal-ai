from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.features.laws import library, store

router = APIRouter(prefix="/laws", tags=["Laws"])


def _require_laws() -> None:
    if not store.DEFAULT_PATH.exists():
        raise HTTPException(503, "The laws are not downloaded yet. See docs/database.md.")


def _public(law: dict) -> dict:
    return {key: value for key, value in law.items() if key != "record"}


@router.get("")
def list_laws():
    _require_laws()
    return [_public(law) for law in library.laws().values()]


@router.get("/comparisons")
def list_comparisons():
    _require_laws()
    return library.comparisons()


@router.get("/{act}")
def read_law(act: str):
    _require_laws()

    if act not in library.laws():
        raise HTTPException(404, "We do not have this law.")

    return {**_public(library.laws()[act]), "contents": library.contents(act)}


@router.get("/{act}/section")
def read_section(act: str, number: str):
    """The number is a parameter because some contain spaces: "23 to 26"."""

    _require_laws()

    if not (found := library.section(act, number)):
        raise HTTPException(404, "We do not have this section.")

    return found
