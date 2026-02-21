from __future__ import annotations

from dataclasses import dataclass
import importlib.util
import shutil
from typing import Literal

from . import mcts as py_mcts
from .game import State

EngineName = Literal["python", "numba", "ocaml"]


@dataclass(frozen=True, slots=True)
class EngineInfo:
    name: str
    available: bool
    detail: str | None = None


def _numba_available() -> EngineInfo:
    spec = importlib.util.find_spec("numba")
    return EngineInfo(name="numba", available=spec is not None, detail=None if spec else "numba not installed")


def _ocaml_available() -> EngineInfo:
    dune = shutil.which("dune")
    ocamlopt = shutil.which("ocamlopt")
    if dune is None or ocamlopt is None:
        return EngineInfo(
            name="ocaml",
            available=False,
            detail="missing dune/ocamlopt",
        )
    return EngineInfo(name="ocaml", available=True)


def available_engines() -> list[EngineInfo]:
    return [
        EngineInfo(name="python", available=True),
        _numba_available(),
        _ocaml_available(),
    ]


def mcts_search(
    state: State,
    *,
    engine: EngineName = "python",
    time_limit_s: float = 0.5,
    iter_limit: int | None = None,
    c: float = 1.4,
    seed: int | None = None,
    rollout: str = "random",
) -> py_mcts.SearchResult:
    if engine == "python":
        return py_mcts.mcts_search(
            state,
            time_limit_s=time_limit_s,
            iter_limit=iter_limit,
            c=c,
            seed=seed,
            rollout=rollout,
        )
    if engine == "numba":
        from . import mcts_numba

        return mcts_numba.mcts_search_numba(
            state,
            time_limit_s=time_limit_s,
            iter_limit=iter_limit,
            c=c,
            seed=seed,
            rollout=rollout,
        )
    if engine == "ocaml":
        from . import mcts_ocaml

        return mcts_ocaml.mcts_search_ocaml(
            state,
            time_limit_s=time_limit_s,
            iter_limit=iter_limit,
            c=c,
            seed=seed,
            rollout=rollout,
        )
    raise ValueError(f"Unknown engine: {engine!r}")

