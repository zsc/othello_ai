from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

from . import game
from .mcts import ActionStat, SearchResult
from .serialize import hex64


def _engine_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "ocaml" / "othello_engine"


def _engine_bin() -> Path:
    return _engine_dir() / "_build" / "default" / "bin" / "othello_engine.exe"


def ensure_built() -> Path:
    bin_path = _engine_bin()
    if bin_path.exists():
        return bin_path
    dune = shutil.which("dune")
    if dune is None:
        raise RuntimeError("OCaml backend requires `dune` to be installed")
    subprocess.run([dune, "build", "./bin/othello_engine.exe"], cwd=_engine_dir(), check=True)
    if not bin_path.exists():
        raise RuntimeError(f"OCaml backend build succeeded but binary missing: {bin_path}")
    return bin_path


def mcts_search_ocaml(
    state: game.State,
    *,
    time_limit_s: float = 0.5,
    iter_limit: int | None = None,
    c: float = 1.4,
    seed: int | None = None,
    rollout: str = "random",
) -> SearchResult:
    if game.is_terminal(state):
        raise ValueError("mcts_search_ocaml() called on terminal state")

    bin_path = ensure_built()
    iter_arg = str(iter_limit or 0)
    seed_arg = str(seed or 0)

    cp = subprocess.run(
        [
            str(bin_path),
            "--black",
            hex64(state.black),
            "--white",
            hex64(state.white),
            "--to-move",
            str(state.to_move),
            "--time",
            str(float(time_limit_s)),
            "--iter",
            iter_arg,
            "--c",
            str(float(c)),
            "--seed",
            seed_arg,
            "--rollout",
            rollout,
        ],
        cwd=_engine_dir(),
        capture_output=True,
        text=True,
        check=True,
    )

    out = json.loads((cp.stdout or "").strip() or "{}")
    action = int(out["action"])
    sims = int(out.get("sims", 0))
    stat_obj = out.get("stat")
    stat = None
    if isinstance(stat_obj, dict) and action != -1:
        stat = ActionStat(action=action, visits=int(stat_obj["visits"]), q=float(stat_obj["q"]))
    return SearchResult(action=action, sims=sims, stat=stat)

