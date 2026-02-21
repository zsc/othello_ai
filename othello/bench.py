from __future__ import annotations

import argparse
from statistics import mean, stdev
from time import perf_counter

from . import game
from .engines import available_engines, mcts_search


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m othello.bench")
    p.add_argument("--time", type=float, default=1.0, help="Time limit per search (seconds). Ignored if --iter > 0.")
    p.add_argument("--iter", type=int, default=0, help="Iteration limit per search (if > 0).")
    p.add_argument("--repeat", type=int, default=5, help="Repeats per engine (after warmup).")
    p.add_argument("--rollout", choices=["random", "bias"], default="random")
    p.add_argument("--c", type=float, default=1.4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--engines", nargs="*", default=["python", "numba", "ocaml"])
    args = p.parse_args()

    state = game.initial_state()

    print("Engines:")
    info = {e.name: e for e in available_engines()}
    for name in args.engines:
        e = info.get(name)
        if e is None:
            print(f"  - {name}: unknown")
        else:
            print(f"  - {name}: {'ok' if e.available else 'missing'}{(' (' + e.detail + ')') if e.detail else ''}")
    print()

    iter_limit = args.iter if args.iter > 0 else None

    for engine in args.engines:
        if engine in info and not info[engine].available:
            continue

        # Warmup (JIT/build)
        try:
            mcts_search(
                state,
                engine=engine,  # type: ignore[arg-type]
                time_limit_s=0.01,
                iter_limit=10,
                c=args.c,
                seed=args.seed,
                rollout=args.rollout,
            )
        except Exception as e:  # noqa: BLE001
            print(f"{engine}: warmup failed: {e}")
            continue

        rates: list[float] = []
        sims_list: list[int] = []
        dts: list[float] = []

        for r in range(args.repeat):
            t0 = perf_counter()
            result = mcts_search(
                state,
                engine=engine,  # type: ignore[arg-type]
                time_limit_s=args.time,
                iter_limit=iter_limit,
                c=args.c,
                seed=args.seed + r,
                rollout=args.rollout,
            )
            dt = perf_counter() - t0
            sims = result.sims
            rate = sims / dt if dt > 0 else float("inf")
            rates.append(rate)
            sims_list.append(sims)
            dts.append(dt)

        m = mean(rates)
        sd = stdev(rates) if len(rates) > 1 else 0.0
        print(
            f"{engine}: {m:,.0f} sims/s (sd {sd:,.0f}) | sims avg={mean(sims_list):.0f} | dt avg={mean(dts):.3f}s"
        )


if __name__ == "__main__":
    main()

