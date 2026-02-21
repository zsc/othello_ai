from __future__ import annotations

import argparse
import sys
import time

from . import game
from .constants import BLACK, WHITE
from .coords import coord_to_index
from .engines import mcts_search
from .record import GameRecord, MoveEval
from .tui import format_action, render_board


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m othello.cli")
    sub = p.add_subparsers(dest="cmd", required=True)

    play = sub.add_parser("play", help="Play a game (human vs AI, AI vs AI)")
    play.add_argument("--black", choices=["human", "mcts"], default="human")
    play.add_argument("--white", choices=["human", "mcts"], default="mcts")
    play.add_argument("--time", type=float, default=0.5, help="Seconds per move (MCTS)")
    play.add_argument(
        "--iter",
        type=int,
        default=0,
        help="Iterations per move (MCTS). If >0, overrides --time.",
    )
    play.add_argument("--c", type=float, default=1.4, help="UCT exploration constant")
    play.add_argument("--seed", type=int, default=0, help="RNG seed (MCTS)")
    play.add_argument("--rollout", choices=["random", "bias"], default="random")
    play.add_argument("--engine", choices=["python", "numba", "ocaml"], default="python", help="MCTS backend engine")
    play.add_argument("--no-legal", action="store_true", help="Do not mark legal moves with '*'")
    play.add_argument("--load", metavar="PATH", help="Load a saved record (JSON) and continue from it")
    play.add_argument("--save", metavar="PATH", help="Auto-save record (JSON) on exit/end")

    replay = sub.add_parser("replay", help="Replay a saved record (JSON)")
    replay.add_argument("file", help="Record JSON file")
    replay.add_argument("--delay", type=float, default=0.45, help="Delay seconds for 'play' in replay mode")

    return p.parse_args(argv)


def _side_name(side: int) -> str:
    return "black" if side == BLACK else "white"


def _player_kind(args: argparse.Namespace, side: int) -> str:
    return args.black if side == BLACK else args.white


def _print_human_help() -> None:
    print(
        "Commands: <coord> (e.g. c4), pass, moves, undo [n], history, replay, save <path>, load <path>, help, quit"
    )


def _print_replay_help() -> None:
    print("Replay: < prev, > next, start |<, end >|, goto N, play [delay], back, help")


def _format_history(actions: list[int]) -> str:
    parts: list[str] = []
    for i in range(0, len(actions), 2):
        move_no = i // 2 + 1
        b = format_action(actions[i])
        w = format_action(actions[i + 1]) if i + 1 < len(actions) else ""
        parts.append(f"{move_no}. {b}{(' ' + w) if w else ''}")
    return "\n".join(parts)


def _replay_loop(record: GameRecord, *, delay_s: float = 0.45) -> None:
    idx = 0
    last_idx = len(record.states) - 1
    render_now = True
    while True:
        if render_now:
            state = record.states[idx]
            if idx == 0:
                header = f"[Replay {idx}/{last_idx}]"
            else:
                header = f"[Replay {idx}/{last_idx}] last={format_action(record.actions[idx - 1])}"
            print(header)
            print(render_board(state, show_legal=False))
        else:
            render_now = True

        try:
            raw = input("replay> ").strip().lower()
        except EOFError:
            return

        if raw in {"back", "live", "q", "quit", "exit"}:
            return
        if raw in {"help", "?"}:
            _print_replay_help()
            continue
        if raw in {"<", "prev"}:
            idx = max(0, idx - 1)
            continue
        if raw in {">", "next"}:
            idx = min(last_idx, idx + 1)
            continue
        if raw in {"start", "|<", "<<"}:
            idx = 0
            continue
        if raw in {"end", ">|", ">>"}:
            idx = last_idx
            continue
        if raw.startswith("goto "):
            try:
                idx = int(raw.split()[1])
                idx = max(0, min(last_idx, idx))
            except ValueError:
                print("Error: expected 'goto N'")
            continue
        if raw.startswith("play"):
            delay = delay_s
            parts = raw.split()
            if len(parts) >= 2:
                try:
                    delay = float(parts[1])
                except ValueError:
                    print("Error: expected 'play [delay]'")
                    continue
            try:
                while idx < last_idx:
                    idx += 1
                    state = record.states[idx]
                    print(f"[Replay {idx}/{last_idx}] last={format_action(record.actions[idx - 1])}")
                    print(render_board(state, show_legal=False))
                    time.sleep(max(0.0, delay))
            except KeyboardInterrupt:
                print("(paused)")
            render_now = False
            continue
        if raw.isdigit():
            idx = max(0, min(last_idx, int(raw)))
            continue

        print("Unknown command. Type 'help'.")


def _cmd_play(args: argparse.Namespace) -> int:
    if args.load:
        record = GameRecord.load(args.load)
    else:
        meta = {
            "black": args.black,
            "white": args.white,
            "mcts": {
                "time": args.time,
                "iter": args.iter,
                "c": args.c,
                "seed": args.seed,
                "rollout": args.rollout,
                "engine": args.engine,
            },
        }
        record = GameRecord.new(game.initial_state(), meta=meta)

    state = record.current_state()
    ply = len(record.actions)

    try:
        while True:
            print(render_board(state, show_legal=not args.no_legal))
            if game.is_terminal(state):
                break

            legal = game.legal_actions(state)
            kind = _player_kind(args, state.to_move)
            side = _side_name(state.to_move)

            if kind == "mcts":
                iter_limit = args.iter if args.iter and args.iter > 0 else None
                result = mcts_search(
                    state,
                    engine=args.engine,
                    time_limit_s=args.time,
                    iter_limit=iter_limit,
                    c=args.c,
                    seed=args.seed + ply,
                    rollout=args.rollout,
                )
                action = result.action
                eval_obj = None
                if result.stat is not None:
                    eval_obj = MoveEval(q=result.stat.q, visits=result.stat.visits, sims=result.sims)
                    q_pct = 100.0 * eval_obj.q
                    print(
                        f"{side} plays: {format_action(action)} (Q={eval_obj.q:.3f} ~ {q_pct:.1f}%, "
                        f"visits={eval_obj.visits}, sims={eval_obj.sims})"
                    )
                else:
                    print(f"{side} plays: {format_action(action)}")
                state = game.apply_action(state, action)
                record.append(action, state, eval=eval_obj)
                ply += 1
                continue

            if kind != "human":
                raise ValueError(f"Unknown player kind: {kind!r}")

            while True:
                raw = input(f"{side}> ").strip()
                if not raw:
                    continue
                cmd = raw.strip().lower()

                if cmd in {"quit", "exit", "q"}:
                    return 0
                if cmd in {"help", "?"}:
                    _print_human_help()
                    continue
                if cmd == "moves":
                    if legal == [-1]:
                        print("Only legal action is: pass")
                    else:
                        print("Legal actions:", ", ".join(format_action(a) for a in legal))
                    continue
                if cmd.startswith("save "):
                    path = raw.split(maxsplit=1)[1].strip()
                    record.save(path)
                    print(f"Saved: {path}")
                    continue
                if cmd.startswith("load "):
                    path = raw.split(maxsplit=1)[1].strip()
                    record = GameRecord.load(path)
                    state = record.current_state()
                    ply = len(record.actions)
                    print(f"Loaded: {path}")
                    break
                if cmd.startswith("undo"):
                    parts = cmd.split()
                    n = 1
                    if len(parts) >= 2:
                        try:
                            n = int(parts[1])
                        except ValueError:
                            print("Error: expected 'undo [n]'")
                            continue
                    try:
                        record.undo(n)
                        state = record.current_state()
                        ply = len(record.actions)
                    except ValueError as e:
                        print(f"Error: {e}")
                    break
                if cmd == "replay":
                    _replay_loop(record)
                    break
                if cmd == "history":
                    print(_format_history(record.actions))
                    continue

                try:
                    action = -1 if cmd == "pass" else coord_to_index(cmd)
                    state = game.apply_action(state, action)
                    record.append(action, state)
                    ply += 1
                    break
                except ValueError as e:
                    print(f"Error: {e}")
                    if legal == [-1]:
                        print("Only legal action is: pass")
                    else:
                        pretty = ", ".join(format_action(a) for a in legal)
                        print(f"Legal actions: {pretty}")
            continue

        print(render_board(state, show_legal=False))
        b, w = game.count_discs(state)
        win = game.winner(state)
        if win is None:
            result = "Draw"
        elif win == BLACK:
            result = "Black wins"
        else:
            result = "White wins"
        print(f"Final: X={b} O={w} -> {result}")
        return 0
    finally:
        if getattr(args, "save", None):
            record.save(args.save)


def _cmd_replay(args: argparse.Namespace) -> int:
    record = GameRecord.load(args.file)
    _replay_loop(record, delay_s=args.delay)
    return 0


def main() -> None:
    args = _parse_args(sys.argv[1:])
    if args.cmd == "play":
        raise SystemExit(_cmd_play(args))
    if args.cmd == "replay":
        raise SystemExit(_cmd_replay(args))
    raise SystemExit(2)


if __name__ == "__main__":
    main()
