from __future__ import annotations

import argparse
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import webbrowser

from . import game
from .bitboard import iter_bits
from .coords import bit_to_index
from .engines import mcts_search
from .serialize import state_from_json, state_to_json


_ASSETS_DIR = Path(__file__).resolve().parent / "web_assets"


def _moves_list(moves_bb: int) -> list[int]:
    return sorted(bit_to_index(b) for b in iter_bits(moves_bb))


def _state_info(state: game.State) -> dict:
    b_count, w_count = game.count_discs(state)
    terminal = game.is_terminal(state)
    moves_bb = 0 if terminal else game.legal_moves(state)
    actions = [] if terminal else game.legal_actions(state)
    win = game.winner(state) if terminal else None
    return {
        "state": state_to_json(state),
        "counts": {"black": b_count, "white": w_count},
        "terminal": terminal,
        "winner": win,
        "legal_actions": actions,
        "legal_moves": _moves_list(moves_bb),
    }


class _Handler(BaseHTTPRequestHandler):
    server_version = "othello-web/0.1"

    def log_message(self, fmt: str, *args) -> None:  # pragma: no cover
        return super().log_message(fmt, *args)

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> object:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if path == "/":
            path = "/index.html"

        rel = path.lstrip("/")
        candidate = (_ASSETS_DIR / rel).resolve()
        if _ASSETS_DIR not in candidate.parents and candidate != _ASSETS_DIR:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not candidate.exists() or not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        ctype, _enc = mimetypes.guess_type(candidate.name)
        if candidate.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif candidate.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif candidate.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        else:
            ctype = ctype or "application/octet-stream"

        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except Exception as e:  # noqa: BLE001
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {e}"})
            return

        try:
            if path == "/api/initial":
                self._send_json(HTTPStatus.OK, _state_info(game.initial_state()))
                return

            if path == "/api/apply":
                if not isinstance(body, dict):
                    raise ValueError("Expected JSON object")
                state = state_from_json(body.get("state"))
                action = int(body.get("action"))
                next_state = game.apply_action(state, action)
                self._send_json(HTTPStatus.OK, _state_info(next_state))
                return

            if path == "/api/mcts":
                if not isinstance(body, dict):
                    raise ValueError("Expected JSON object")
                state = state_from_json(body.get("state"))
                engine = str(body.get("engine", "python"))
                time_limit_s = float(body.get("time_limit_s", 0.5))
                iter_limit_raw = body.get("iter_limit")
                iter_limit = None if iter_limit_raw in (None, 0, "0") else int(iter_limit_raw)
                c = float(body.get("c", 1.4))
                seed = body.get("seed")
                seed_int = None if seed in (None, "", "null") else int(seed)
                rollout = str(body.get("rollout", "random"))
                result = mcts_search(
                    state,
                    engine=engine,  # type: ignore[arg-type]
                    time_limit_s=time_limit_s,
                    iter_limit=iter_limit,
                    c=c,
                    seed=seed_int,
                    rollout=rollout,
                )
                payload: dict[str, object] = {"action": result.action, "engine": engine}
                if result.stat is not None:
                    payload["stat"] = {
                        "q": result.stat.q,
                        "visits": result.stat.visits,
                        "sims": result.sims,
                    }
                self._send_json(HTTPStatus.OK, payload)
                return

            if path == "/api/build_timeline":
                if not isinstance(body, dict):
                    raise ValueError("Expected JSON object")
                actions_obj = body.get("actions", [])
                if not isinstance(actions_obj, list):
                    raise ValueError("actions must be a list")
                actions = [int(a) for a in actions_obj]

                state0_obj = body.get("state0")
                if state0_obj is None:
                    states_obj = body.get("states")
                    if isinstance(states_obj, list) and states_obj:
                        state0_obj = states_obj[0]
                if state0_obj is None:
                    state0_obj = body.get("state")
                if state0_obj is None:
                    raise ValueError("Missing state0")

                state = state_from_json(state0_obj)
                timeline = [_state_info(state)]
                for a in actions:
                    state = game.apply_action(state, int(a))
                    timeline.append(_state_info(state))
                self._send_json(HTTPStatus.OK, {"actions": actions, "timeline": timeline})
                return
        except ValueError as e:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            return
        except Exception as e:  # noqa: BLE001
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})


def serve(*, host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    if not _ASSETS_DIR.exists():
        raise RuntimeError(f"Missing web assets directory: {_ASSETS_DIR}")

    httpd = ThreadingHTTPServer((host, port), _Handler)
    url = f"http://{host}:{port}/"
    print(f"Serving on {url}")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    httpd.serve_forever()


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m othello.web")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-open", action="store_true", help="Do not open the browser automatically")
    args = p.parse_args()
    serve(host=args.host, port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    main()
