from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path

from . import game
from .serialize import state_from_json, state_to_json


@dataclass(frozen=True, slots=True)
class MoveEval:
    q: float
    visits: int
    sims: int

    def to_json(self) -> dict[str, object]:
        return {"q": float(self.q), "visits": int(self.visits), "sims": int(self.sims)}

    @classmethod
    def from_json(cls, obj: object) -> "MoveEval":
        if not isinstance(obj, dict):
            raise ValueError("eval must be an object")
        return cls(q=float(obj.get("q")), visits=int(obj.get("visits")), sims=int(obj.get("sims")))


@dataclass(slots=True)
class GameRecord:
    states: list[game.State] = field(default_factory=list)
    actions: list[int] = field(default_factory=list)
    evals: list[MoveEval | None] = field(default_factory=list)  # aligned with actions
    meta: dict[str, object] = field(default_factory=dict)
    version: int = 1

    @classmethod
    def new(cls, state: game.State, *, meta: dict[str, object] | None = None) -> "GameRecord":
        return cls(states=[state], actions=[], evals=[], meta={} if meta is None else dict(meta))

    def current_state(self) -> game.State:
        if not self.states:
            raise ValueError("Record has no states")
        return self.states[-1]

    def append(self, action: int, next_state: game.State, *, eval: MoveEval | None = None) -> None:
        self.actions.append(int(action))
        self.evals.append(eval)
        self.states.append(next_state)

    def undo(self, n: int = 1) -> None:
        if n <= 0:
            return
        if n > len(self.actions):
            raise ValueError("Cannot undo beyond start of record")
        for _ in range(n):
            self.actions.pop()
            self.evals.pop()
            self.states.pop()

    def to_json(self) -> dict[str, object]:
        return {
            "version": self.version,
            "meta": self.meta,
            "actions": list(self.actions),
            "evals": [e.to_json() if e is not None else None for e in self.evals],
            "states": [state_to_json(s) for s in self.states],
        }

    @classmethod
    def from_json(cls, obj: object) -> "GameRecord":
        if not isinstance(obj, dict):
            raise ValueError("Expected JSON object")
        version = int(obj.get("version", 1))
        meta_obj = obj.get("meta", {})
        if not isinstance(meta_obj, dict):
            raise ValueError("meta must be an object")
        actions_obj = obj.get("actions", [])
        evals_obj = obj.get("evals", None)
        states_obj = obj.get("states", [])
        if not isinstance(actions_obj, list) or not isinstance(states_obj, list):
            raise ValueError("actions/states must be lists")

        actions = [int(a) for a in actions_obj]
        if evals_obj is None:
            evals = [None] * len(actions)
        else:
            if not isinstance(evals_obj, list):
                raise ValueError("evals must be a list")
            evals = [None if e is None else MoveEval.from_json(e) for e in evals_obj]
        states = [state_from_json(s) for s in states_obj]
        if not states:
            raise ValueError("Record must contain at least one state")
        if len(states) != len(actions) + 1:
            raise ValueError("Expected len(states) == len(actions) + 1")
        if len(evals) != len(actions):
            raise ValueError("Expected len(evals) == len(actions)")

        return cls(states=states, actions=actions, evals=evals, meta=dict(meta_obj), version=version)

    def validate(self) -> None:
        if len(self.evals) != len(self.actions):
            raise ValueError("Expected len(evals) == len(actions)")
        s = self.states[0]
        for i, a in enumerate(self.actions):
            s = game.apply_action(s, a)
            if s != self.states[i + 1]:
                raise ValueError(f"State mismatch at ply {i + 1}")

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.write_text(json.dumps(self.to_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, *, validate: bool = True) -> "GameRecord":
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        rec = cls.from_json(data)
        if validate:
            rec.validate()
        return rec
