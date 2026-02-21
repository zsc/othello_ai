from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import platform
import sys
from time import perf_counter
from typing import Any

from . import game
from .constants import BLACK, WHITE
from .coords import index_to_coord
from .engines import EngineName, available_engines, mcts_search


@dataclass(frozen=True, slots=True)
class GameResult:
    black_engine: EngineName
    white_engine: EngineName
    winner: int | None  # BLACK/WHITE/None
    black_discs: int
    white_discs: int
    plies: int
    actions: list[int]
    evals: list[dict[str, Any] | None]
    move_times_s: list[float]

    def score_for_engine(self, engine: EngineName) -> float:
        if self.winner is None:
            return 0.5
        if self.winner == BLACK:
            return 1.0 if engine == self.black_engine else 0.0
        if self.winner == WHITE:
            return 1.0 if engine == self.white_engine else 0.0
        raise ValueError("invalid winner")


def _play_one_game(
    *,
    black_engine: EngineName,
    white_engine: EngineName,
    time_limit_s: float,
    c: float,
    seed: int,
    rollout: str,
) -> GameResult:
    state = game.initial_state()
    actions: list[int] = []
    evals: list[dict[str, Any] | None] = []
    move_times: list[float] = []

    ply = 0
    while not game.is_terminal(state):
        engine = black_engine if state.to_move == BLACK else white_engine
        iter_limit = None  # time-based budget only

        t0 = perf_counter()
        result = mcts_search(
            state,
            engine=engine,
            time_limit_s=time_limit_s,
            iter_limit=iter_limit,
            c=c,
            seed=seed + ply,
            rollout=rollout,
        )
        dt = perf_counter() - t0

        action = result.action
        state = game.apply_action(state, action)

        actions.append(action)
        move_times.append(dt)
        if result.stat is None:
            evals.append(None)
        else:
            evals.append({"q": result.stat.q, "visits": result.stat.visits, "sims": result.sims})
        ply += 1

    b, w = game.count_discs(state)
    win = game.winner(state)
    return GameResult(
        black_engine=black_engine,
        white_engine=white_engine,
        winner=win,
        black_discs=b,
        white_discs=w,
        plies=len(actions),
        actions=actions,
        evals=evals,
        move_times_s=move_times,
    )


def _win_draw_loss(results: list[GameResult], engine: EngineName) -> tuple[int, int, int]:
    wins = 0
    draws = 0
    losses = 0
    for r in results:
        if r.winner is None:
            draws += 1
        elif r.winner == BLACK:
            wins += 1 if engine == r.black_engine else 0
            losses += 1 if engine == r.white_engine else 0
        elif r.winner == WHITE:
            wins += 1 if engine == r.white_engine else 0
            losses += 1 if engine == r.black_engine else 0
        else:
            raise ValueError("invalid winner")
    return wins, draws, losses


def _score(results: list[GameResult], engine: EngineName) -> float:
    return sum(r.score_for_engine(engine) for r in results)


def _coord_actions(actions: list[int]) -> list[str]:
    out: list[str] = []
    for a in actions:
        out.append("pass" if a == -1 else index_to_coord(a))
    return out


def _html_report(
    *,
    engines: list[EngineName],
    results: list[GameResult],
    time_limit_s: float,
    c: float,
    rollout: str,
    games_per_pair: int,
    seed: int,
) -> str:
    now = datetime.now(timezone.utc).astimezone()
    total_games = len(results)

    # Overall standings
    per_engine = {}
    for e in engines:
        games = [r for r in results if r.black_engine == e or r.white_engine == e]
        w, d, l = _win_draw_loss(games, e)
        score = _score(games, e)
        per_engine[e] = {"games": len(games), "w": w, "d": d, "l": l, "score": score}

    standings = sorted(engines, key=lambda e: (per_engine[e]["score"], per_engine[e]["w"]), reverse=True)

    def esc(s: str) -> str:
        return html.escape(s, quote=True)

    def fmt_pct(x: float) -> str:
        return f"{x * 100:.1f}%"

    # Pairwise matrix (expected score, i vs j)
    matrix: dict[tuple[str, str], dict[str, Any]] = {}
    for i in engines:
        for j in engines:
            if i == j:
                matrix[(i, j)] = {"text": "—"}
                continue
            games = [r for r in results if {r.black_engine, r.white_engine} == {i, j}]
            score = _score(games, i)
            total = len(games)
            w, d, l = _win_draw_loss(games, i)
            matrix[(i, j)] = {
                "text": f"{fmt_pct(score / total) if total else '—'}",
                "detail": f"{w}-{d}-{l} (score {score:.1f}/{total})",
            }

    # Build HTML
    css = """
    body { font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial; margin: 24px; color: #111; }
    h1 { margin: 0 0 6px 0; }
    .sub { color: #444; margin-bottom: 18px; }
    .grid { display: grid; grid-template-columns: 1fr; gap: 14px; max-width: 1100px; }
    .card { border: 1px solid #ddd; border-radius: 12px; padding: 14px 16px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #e2e2e2; padding: 8px 10px; text-align: center; font-size: 14px; }
    th { background: #fafafa; }
    td.left, th.left { text-align: left; }
    .muted { color: #666; font-size: 13px; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
    .small { font-size: 12px; color: #555; }
    details summary { cursor: pointer; }
    """

    # Standings table
    rows = []
    for e in standings:
        info = per_engine[e]
        rows.append(
            f"<tr><td class='left mono'>{esc(e)}</td>"
            f"<td>{info['games']}</td><td>{info['w']}</td><td>{info['d']}</td><td>{info['l']}</td>"
            f"<td>{info['score']:.1f}</td><td>{fmt_pct(info['score']/info['games']) if info['games'] else '—'}</td></tr>"
        )
    standings_html = (
        "<table><thead><tr>"
        "<th class='left'>Engine</th><th>Games</th><th>W</th><th>D</th><th>L</th><th>Score</th><th>Score%</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )

    # Matrix table
    head = "<tr><th class='left'>vs</th>" + "".join(f"<th class='mono'>{esc(e)}</th>" for e in engines) + "</tr>"
    body_rows = []
    for i in engines:
        tds = [f"<th class='left mono'>{esc(i)}</th>"]
        for j in engines:
            cell = matrix[(i, j)]
            if i == j:
                tds.append("<td>—</td>")
            else:
                detail = esc(cell["detail"])
                text = esc(cell["text"])
                tds.append(f"<td title='{detail}'>{text}<div class='small'>{detail}</div></td>")
        body_rows.append("<tr>" + "".join(tds) + "</tr>")
    matrix_html = "<table><thead>" + head + "</thead><tbody>" + "".join(body_rows) + "</tbody></table>"

    # Game list (compact)
    game_items = []
    for idx, r in enumerate(results):
        win_txt = "Draw" if r.winner is None else ("Black" if r.winner == BLACK else "White")
        score_b = r.score_for_engine(r.black_engine)
        score_w = r.score_for_engine(r.white_engine)
        game_items.append(
            {
                "i": idx,
                "black": r.black_engine,
                "white": r.white_engine,
                "winner": win_txt,
                "discs": f"X={r.black_discs} O={r.white_discs}",
                "plies": r.plies,
                "score_b": score_b,
                "score_w": score_w,
                "moves": _coord_actions(r.actions),
            }
        )

    games_json = json.dumps(game_items)

    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Othello Engine Tournament Report</title>
    <style>{css}</style>
  </head>
  <body>
    <h1>Othello Engine Tournament Report</h1>
    <div class="sub">
      Generated: <span class="mono">{esc(now.isoformat())}</span> |
      Total games: <b>{total_games}</b>
    </div>

    <div class="grid">
      <div class="card">
        <div><b>Settings</b></div>
        <div class="muted">
          time per move: <span class="mono">{time_limit_s:.3f}s</span> |
          games per pairing: <span class="mono">{games_per_pair}</span> |
          rollout: <span class="mono">{esc(rollout)}</span> |
          UCT c: <span class="mono">{c:.3g}</span> |
          seed: <span class="mono">{seed}</span>
        </div>
        <div class="muted">
          platform: <span class="mono">{esc(platform.platform())}</span> |
          python: <span class="mono">{esc(sys.version.split()[0])}</span>
        </div>
      </div>

      <div class="card">
        <div><b>Standings</b></div>
        {standings_html}
      </div>

      <div class="card">
        <div><b>Pairwise score matrix</b> <span class="muted">(cell = expected score% for row engine; tooltip shows W-D-L)</span></div>
        {matrix_html}
      </div>

      <div class="card">
        <details>
          <summary><b>Games</b> <span class="muted">(click to expand)</span></summary>
          <div id="games"></div>
        </details>
      </div>
    </div>

    <script>
      const games = {games_json};
      const root = document.getElementById('games');
      const mk = (tag, cls, text) => {{
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined) e.textContent = text;
        return e;
      }};

      for (const g of games) {{
        const wrap = mk('div', 'card');
        const h = mk('div', 'mono');
        h.textContent = `#${{g.i+1}}  ${{g.black}} (Black) vs ${{g.white}} (White)  ->  ${{g.winner}}  (${{g.discs}}, plies=${{g.plies}})`;
        wrap.appendChild(h);

        const moves = mk('div', 'small mono');
        moves.textContent = g.moves.join(' ');
        wrap.appendChild(moves);
        root.appendChild(wrap);
      }}
    </script>
  </body>
</html>
"""


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m othello.tournament")
    p.add_argument("--time", type=float, default=0.05, help="Time budget per move (seconds)")
    p.add_argument("--games", type=int, default=10, help="Games per pairing (colors will be swapped)")
    p.add_argument("--rollout", choices=["random", "bias"], default="bias")
    p.add_argument("--c", type=float, default=1.4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="reports/engine_tournament.html", help="Output HTML path")
    p.add_argument("--json", default="reports/engine_tournament.json", help="Output raw JSON path")
    args = p.parse_args()

    engines: list[EngineName] = ["python", "numba", "ocaml"]
    info = {e.name: e for e in available_engines()}
    for e in engines:
        if e in info and not info[e].available:
            raise SystemExit(f"Engine not available: {e} ({info[e].detail})")

    # warmups (JIT/build)
    state = game.initial_state()
    for e in engines:
        mcts_search(state, engine=e, time_limit_s=0.01, iter_limit=10, seed=args.seed, rollout=args.rollout, c=args.c)

    results: list[GameResult] = []

    pairs = [("python", "numba"), ("python", "ocaml"), ("numba", "ocaml")]
    n = int(args.games)
    if n <= 0:
        raise SystemExit("--games must be > 0")

    games_a_black = (n + 1) // 2
    games_b_black = n // 2

    game_id = 0
    for a, b in pairs:
        for i in range(games_a_black):
            results.append(
                _play_one_game(
                    black_engine=a,  # type: ignore[arg-type]
                    white_engine=b,  # type: ignore[arg-type]
                    time_limit_s=float(args.time),
                    c=float(args.c),
                    seed=int(args.seed) + game_id * 10_000,
                    rollout=args.rollout,
                )
            )
            game_id += 1
        for i in range(games_b_black):
            results.append(
                _play_one_game(
                    black_engine=b,  # type: ignore[arg-type]
                    white_engine=a,  # type: ignore[arg-type]
                    time_limit_s=float(args.time),
                    c=float(args.c),
                    seed=int(args.seed) + game_id * 10_000,
                    rollout=args.rollout,
                )
            )
            game_id += 1

    out_html = Path(args.out)
    out_json = Path(args.json)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "time_limit_s": float(args.time),
            "games_per_pairing": n,
            "rollout": args.rollout,
            "c": float(args.c),
            "seed": int(args.seed),
        },
        "results": [
            {
                "black": r.black_engine,
                "white": r.white_engine,
                "winner": r.winner,
                "black_discs": r.black_discs,
                "white_discs": r.white_discs,
                "plies": r.plies,
                "actions": r.actions,
                "evals": r.evals,
                "move_times_s": r.move_times_s,
            }
            for r in results
        ],
    }
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    report = _html_report(
        engines=engines,
        results=results,
        time_limit_s=float(args.time),
        c=float(args.c),
        rollout=args.rollout,
        games_per_pair= n,
        seed=int(args.seed),
    )
    out_html.write_text(report, encoding="utf-8")
    print(f"Wrote: {out_html}")
    print(f"Wrote: {out_json}")


if __name__ == "__main__":
    main()

