from __future__ import annotations

from dataclasses import dataclass, field
import math
import random
import time

from . import game
from .heuristics import classify_action


def _player_just_moved(state: game.State) -> int:
    return -state.to_move


def _reward_for_node(*, winner: int | None, node: "Node") -> float:
    if winner is None:
        return 0.5
    return 1.0 if winner == _player_just_moved(node.state) else 0.0


def _rollout_pick_action(
    actions: list[int],
    *,
    rollout: str,
    rng: random.Random,
) -> int:
    if len(actions) == 1:
        return actions[0]
    if rollout == "random":
        return rng.choice(actions)
    if rollout == "bias":
        best_score = max(classify_action(a) for a in actions)
        candidates = [a for a in actions if classify_action(a) == best_score]
        return rng.choice(candidates)
    raise ValueError(f"Unknown rollout policy: {rollout!r}")


@dataclass(slots=True)
class Node:
    state: game.State
    parent: "Node | None" = None
    children: dict[int, "Node"] = field(default_factory=dict)
    untried_actions: list[int] = field(default_factory=list)
    N: int = 0
    W: float = 0.0

    def __post_init__(self) -> None:
        if not self.untried_actions:
            self.untried_actions = game.legal_actions(self.state)

    def uct_select_child(self, *, c: float) -> "Node":
        if not self.children:
            raise ValueError("No children to select from")
        log_N = math.log(self.N)

        def score(child: Node) -> float:
            q = child.W / child.N
            u = c * math.sqrt(log_N / child.N)
            return q + u

        return max(self.children.values(), key=score)


@dataclass(frozen=True, slots=True)
class ActionStat:
    action: int
    visits: int
    q: float  # expected score for the player who chose this action (win=1, draw=0.5, loss=0)


@dataclass(frozen=True, slots=True)
class SearchResult:
    action: int
    sims: int
    stat: ActionStat | None


def mcts_search(
    state: game.State,
    *,
    time_limit_s: float = 0.5,
    iter_limit: int | None = None,
    c: float = 1.4,
    seed: int | None = None,
    rollout: str = "random",
) -> SearchResult:
    if game.is_terminal(state):
        raise ValueError("mcts_search() called on terminal state")

    root_actions = game.legal_actions(state)
    if root_actions == [-1]:
        return SearchResult(action=-1, sims=0, stat=None)
    if not root_actions:
        raise ValueError("No legal actions from non-terminal state")

    rng = random.Random(seed)
    root = Node(state)

    if iter_limit is not None and iter_limit > 0:
        deadline = None
        max_iters = iter_limit
    else:
        max_iters = 1_000_000_000
        if time_limit_s <= 0:
            deadline = time.perf_counter()
        else:
            deadline = time.perf_counter() + time_limit_s

    iters = 0
    while iters < max_iters:
        if deadline is not None and time.perf_counter() >= deadline and iters > 0:
            break
        iters += 1

        node = root

        # Selection
        while not game.is_terminal(node.state) and not node.untried_actions:
            node = node.uct_select_child(c=c)

        # Expansion
        if not game.is_terminal(node.state) and node.untried_actions:
            action = rng.choice(node.untried_actions)
            node.untried_actions.remove(action)
            next_state = game.apply_action(node.state, action)
            child = Node(next_state, parent=node)
            node.children[action] = child
            node = child

        # Simulation
        sim_state = node.state
        while not game.is_terminal(sim_state):
            actions = game.legal_actions(sim_state)
            action = _rollout_pick_action(actions, rollout=rollout, rng=rng)
            sim_state = game.apply_action(sim_state, action)

        win = game.winner(sim_state)

        # Backpropagation
        while node is not None:
            node.N += 1
            node.W += _reward_for_node(winner=win, node=node)
            node = node.parent

    if not root.children:
        action = rng.choice(root_actions)
        return SearchResult(action=action, sims=root.N, stat=None)

    best_action, best_node = max(root.children.items(), key=lambda kv: kv[1].N)
    stat = ActionStat(action=best_action, visits=best_node.N, q=best_node.W / best_node.N)
    return SearchResult(action=best_action, sims=root.N, stat=stat)


def mcts_best_action(
    state: game.State,
    *,
    time_limit_s: float = 0.5,
    iter_limit: int | None = None,
    c: float = 1.4,
    seed: int | None = None,
    rollout: str = "random",
) -> int:
    return mcts_search(
        state,
        time_limit_s=time_limit_s,
        iter_limit=iter_limit,
        c=c,
        seed=seed,
        rollout=rollout,
    ).action
