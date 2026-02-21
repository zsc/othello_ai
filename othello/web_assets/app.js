/* global BigInt */

const el = (id) => document.getElementById(id);

const statusEl = el("status");
const boardEl = el("board");

const blackKindEl = el("blackKind");
const whiteKindEl = el("whiteKind");
const autoPlayEl = el("autoPlay");

const timeLimitEl = el("timeLimit");
const iterLimitEl = el("iterLimit");
const uctCEl = el("uctC");
const seedEl = el("seed");
const rolloutEl = el("rollout");
const engineEl = el("engine");

const newGameBtn = el("newGame");
const passBtn = el("passBtn");
const aiStepBtn = el("aiStep");

const enterReplayBtn = el("enterReplay");
const exitReplayBtn = el("exitReplay");
const downloadBtn = el("download");
const uploadEl = el("upload");

const replayStartBtn = el("replayStart");
const replayPrevBtn = el("replayPrev");
const replayPlayBtn = el("replayPlay");
const replayNextBtn = el("replayNext");
const replayEndBtn = el("replayEnd");
const replayPosEl = el("replayPos");

const movesEl = el("moves");
const evalLineEl = el("evalLine");

let busy = false;
let replayMode = false;
let replayTimer = null;

let timeline = [];
let actions = [];
let evals = [];

let liveInfo = null;
let lastAction = null;
let replayIndex = 0;

function indexToCoord(i) {
  if (i === -1) return "pass";
  const file = "abcdefgh"[i & 7];
  const rank = Math.floor(i / 8) + 1;
  return `${file}${rank}`;
}

function formatMoveList(actionList) {
  const rows = [];
  for (let i = 0; i < actionList.length; i += 2) {
    const moveNo = Math.floor(i / 2) + 1;
    const b = indexToCoord(actionList[i]);
    const w = i + 1 < actionList.length ? indexToCoord(actionList[i + 1]) : "";
    rows.push(`${moveNo}. ${b}${w ? " " + w : ""}`);
  }
  return rows.join("\n");
}

async function apiPost(path, body) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const msg = data && data.error ? data.error : `HTTP ${r.status}`;
    throw new Error(msg);
  }
  return data;
}

function getPlayerKind(toMove) {
  return toMove === 1 ? blackKindEl.value : whiteKindEl.value;
}

function shouldAutoPlay(info) {
  if (!autoPlayEl.checked) return false;
  if (!info || info.terminal) return false;
  return getPlayerKind(info.state.to_move) === "mcts";
}

function getShownInfo() {
  if (!timeline.length) return null;
  if (!replayMode) return liveInfo;
  return timeline[replayIndex].info;
}

function setStatus(text, kind) {
  statusEl.textContent = text;
  statusEl.style.borderColor =
    kind === "danger"
      ? "rgba(251,113,133,0.45)"
      : kind === "ok"
      ? "rgba(34,197,94,0.35)"
      : "rgba(255,255,255,0.12)";
}

function renderBoard(info, { showLegal, highlightAction }) {
  if (!info) return;

  const black = BigInt(info.state.black);
  const white = BigInt(info.state.white);
  const legalSet = new Set(showLegal ? info.legal_moves : []);

  for (const btn of boardEl.querySelectorAll("button.sq")) {
    const i = Number(btn.dataset.index);
    const bit = 1n << BigInt(i);
    const isBlack = (black & bit) !== 0n;
    const isWhite = (white & bit) !== 0n;

    btn.classList.toggle("legal", legalSet.has(i));
    btn.classList.toggle("last", highlightAction === i);

    btn.replaceChildren();
    if (isBlack || isWhite) {
      const disc = document.createElement("div");
      disc.className = `disc ${isBlack ? "black" : "white"}`;
      btn.appendChild(disc);
    }
  }
}

function updateReplayControls() {
  const hasRecord = timeline.length > 0;
  const canReplay = hasRecord && timeline.length > 1;

  enterReplayBtn.disabled = !canReplay || busy || replayMode;
  exitReplayBtn.disabled = !replayMode || busy;
  downloadBtn.disabled = !hasRecord || busy;

  const atStart = replayIndex <= 0;
  const atEnd = replayIndex >= timeline.length - 1;

  replayStartBtn.disabled = !replayMode || busy || atStart;
  replayPrevBtn.disabled = !replayMode || busy || atStart;
  replayNextBtn.disabled = !replayMode || busy || atEnd;
  replayEndBtn.disabled = !replayMode || busy || atEnd;
  replayPlayBtn.disabled = !replayMode || busy || atEnd;

  replayPosEl.textContent = `${timeline.length ? replayIndex : 0}/${Math.max(0, timeline.length - 1)}`;
  replayPlayBtn.textContent = replayTimer ? "Pause" : "Play";
}

function updateGameControls(info) {
  const isTerminal = !!(info && info.terminal);
  const kind = info ? getPlayerKind(info.state.to_move) : "human";
  const onlyPass = info && !isTerminal && info.legal_actions.length === 1 && info.legal_actions[0] === -1;

  newGameBtn.disabled = busy;
  passBtn.disabled = busy || replayMode || isTerminal || kind !== "human" || !onlyPass;
  aiStepBtn.disabled = busy || replayMode || isTerminal || kind !== "mcts";

  blackKindEl.disabled = busy || timeline.length > 1;
  whiteKindEl.disabled = busy || timeline.length > 1;
}

function updateStatus(info) {
  if (!info) {
    setStatus("No state", "danger");
    return;
  }
  const b = info.counts.black;
  const w = info.counts.white;
  const side = info.state.to_move === 1 ? "Black (X)" : "White (O)";
  if (info.terminal) {
    const win =
      info.winner === null ? "Draw" : info.winner === 1 ? "Black wins" : info.winner === -1 ? "White wins" : "Done";
    setStatus(`Terminal — X=${b} O=${w} — ${win}`, "ok");
  } else if (replayMode) {
    setStatus(`Replay — ${side} to move — X=${b} O=${w}`, "");
  } else {
    setStatus(`${side} to move — X=${b} O=${w}`, "");
  }
}

function redraw() {
  const info = getShownInfo();
  updateStatus(info);
  updateGameControls(liveInfo);
  updateReplayControls();
  movesEl.value = formatMoveList(actions);
  evalLineEl.textContent = formatEvalLine();

  const highlight = replayMode ? timeline[replayIndex].lastAction : lastAction;
  renderBoard(info, { showLegal: !replayMode && !!info && !info.terminal, highlightAction: highlight });
}

function formatEvalLine() {
  if (!timeline.length) return "Eval: —";
  const i = replayMode ? replayIndex - 1 : actions.length - 1;
  if (i < 0 || i >= actions.length) return "Eval: —";

  const action = actions[i];
  const prevState = timeline[i].info.state;
  const who = prevState.to_move === 1 ? "Black" : "White";

  const ev = evals[i];
  if (!ev) return `Last: ${indexToCoord(action)} by ${who} | Eval: —`;

  const q = Number(ev.q);
  const qStr = Number.isFinite(q) ? q.toFixed(3) : "—";
  const pct = Number.isFinite(q) ? `${(q * 100).toFixed(1)}%` : "—";
  const visits = ev.visits ?? "—";
  const sims = ev.sims ?? "—";
  return `Last: ${indexToCoord(action)} by ${who} | Q=${qStr} (~${pct}), visits=${visits}, sims=${sims}`;
}

function stopReplayTimer() {
  if (replayTimer) {
    clearInterval(replayTimer);
    replayTimer = null;
  }
}

function setReplayMode(on) {
  stopReplayTimer();
  replayMode = on;
  if (replayMode) {
    replayIndex = 0;
  }
  redraw();
}

function recordInfo(info, actionJustPlayed) {
  timeline.push({ info, lastAction: actionJustPlayed });
}

async function newGame() {
  busy = true;
  stopReplayTimer();
  replayMode = false;
  try {
    const info = await apiPost("/api/initial", {});
    liveInfo = info;
    lastAction = null;
    timeline = [];
    actions = [];
    evals = [];
    recordInfo(info, null);
    setStatus("New game", "ok");
  } catch (e) {
    setStatus(`Error: ${e.message}`, "danger");
  } finally {
    busy = false;
    redraw();
    if (shouldAutoPlay(liveInfo)) {
      await aiMove();
    }
  }
}

async function applyAction(action, evalObj = null) {
  if (!liveInfo || liveInfo.terminal) return;
  busy = true;
  stopReplayTimer();
  try {
    const nextInfo = await apiPost("/api/apply", { state: liveInfo.state, action });
    actions.push(action);
    evals.push(evalObj);
    lastAction = action === -1 ? null : action;
    liveInfo = nextInfo;
    recordInfo(nextInfo, lastAction);
  } catch (e) {
    setStatus(`Error: ${e.message}`, "danger");
  } finally {
    busy = false;
    redraw();
    if (shouldAutoPlay(liveInfo)) {
      await aiMove();
    }
  }
}

async function aiMove() {
  if (!liveInfo || liveInfo.terminal) return;
  if (getPlayerKind(liveInfo.state.to_move) !== "mcts") return;
  busy = true;
  stopReplayTimer();
  try {
    const iterLimit = Number(iterLimitEl.value || "0");
    const params = {
      state: liveInfo.state,
      engine: engineEl.value,
      time_limit_s: Number(timeLimitEl.value || "0.3"),
      iter_limit: iterLimit > 0 ? iterLimit : null,
      c: Number(uctCEl.value || "1.4"),
      seed: Number(seedEl.value || "0") + actions.length,
      rollout: rolloutEl.value,
    };
    const r = await apiPost("/api/mcts", params);
    let evalObj = null;
    if (r && r.stat) {
      evalObj = {
        q: Number(r.stat.q),
        visits: Number(r.stat.visits),
        sims: Number(r.stat.sims),
      };
    }
    await applyAction(Number(r.action), evalObj);
  } catch (e) {
    busy = false;
    setStatus(`Error: ${e.message}`, "danger");
    redraw();
  }
}

function onSquareClick(evt) {
  if (replayMode) return;
  if (!liveInfo || liveInfo.terminal) return;
  if (busy) return;

  const kind = getPlayerKind(liveInfo.state.to_move);
  if (kind !== "human") return;

  const i = Number(evt.currentTarget.dataset.index);
  if (!Number.isFinite(i)) return;
  applyAction(i);
}

function buildBoard() {
  boardEl.replaceChildren();

  for (let row = 0; row < 9; row++) {
    for (let col = 0; col < 9; col++) {
      if (row === 0 && col === 0) {
        const corner = document.createElement("div");
        corner.className = "label";
        boardEl.appendChild(corner);
        continue;
      }

      if (row === 0 && col > 0) {
        const file = document.createElement("div");
        file.className = "label";
        file.textContent = "abcdefgh"[col - 1];
        boardEl.appendChild(file);
        continue;
      }

      if (col === 0 && row > 0) {
        const rank = document.createElement("div");
        rank.className = "label";
        rank.textContent = String(9 - row);
        boardEl.appendChild(rank);
        continue;
      }

      const fileIdx = col - 1;
      const rank = 9 - row;
      const idx = fileIdx + (rank - 1) * 8;

      const sq = document.createElement("button");
      sq.className = "sq";
      sq.dataset.index = String(idx);
      sq.addEventListener("click", onSquareClick);
      boardEl.appendChild(sq);
    }
  }
}

function replayGo(delta) {
  if (!replayMode) return;
  stopReplayTimer();
  replayIndex = Math.max(0, Math.min(timeline.length - 1, replayIndex + delta));
  redraw();
}

function replayTo(pos) {
  if (!replayMode) return;
  stopReplayTimer();
  replayIndex = Math.max(0, Math.min(timeline.length - 1, pos));
  redraw();
}

function toggleReplayPlay() {
  if (!replayMode) return;
  if (replayTimer) {
    stopReplayTimer();
    redraw();
    return;
  }
  replayTimer = setInterval(() => {
    if (replayIndex >= timeline.length - 1) {
      stopReplayTimer();
      redraw();
      return;
    }
    replayIndex += 1;
    redraw();
  }, 450);
  redraw();
}

function downloadRecord() {
  if (!timeline.length) return;
  const payload = {
    version: 1,
    meta: {
      black: blackKindEl.value,
      white: whiteKindEl.value,
      mcts: {
        time: Number(timeLimitEl.value || "0.3"),
        iter: Number(iterLimitEl.value || "0"),
        c: Number(uctCEl.value || "1.4"),
        seed: Number(seedEl.value || "0"),
        rollout: rolloutEl.value,
        engine: engineEl.value,
      },
    },
    actions,
    evals,
    states: timeline.map((t) => t.info.state),
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `othello_record_${Date.now()}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function applyMeta(meta) {
  if (!meta || typeof meta !== "object") return;
  if (meta.black === "human" || meta.black === "mcts") blackKindEl.value = meta.black;
  if (meta.white === "human" || meta.white === "mcts") whiteKindEl.value = meta.white;

  const m = meta.mcts;
  if (!m || typeof m !== "object") return;

  const time = m.time_limit_s ?? m.time ?? timeLimitEl.value;
  const iter = m.iter_limit ?? m.iter ?? iterLimitEl.value;
  const c = m.c ?? uctCEl.value;
  const seed = m.seed ?? seedEl.value;
  const rollout = m.rollout ?? rolloutEl.value;
  const engine = m.engine ?? engineEl.value;

  timeLimitEl.value = String(Number(time));
  iterLimitEl.value = String(Number(iter));
  uctCEl.value = String(Number(c));
  seedEl.value = String(Number(seed));
  if (rollout === "random" || rollout === "bias") rolloutEl.value = rollout;
  if (engine === "python" || engine === "numba" || engine === "ocaml") engineEl.value = engine;
}

async function loadRecordFromObject(obj) {
  if (!obj || typeof obj !== "object") throw new Error("Invalid record JSON");
  if (!Array.isArray(obj.actions)) throw new Error("Record JSON missing 'actions' array");
  const actionsIn = obj.actions.map((a) => Number(a));
  const evalsInRaw = Array.isArray(obj.evals) ? obj.evals : null;

  let state0 = null;
  if (Array.isArray(obj.states) && obj.states.length > 0) state0 = obj.states[0];
  if (!state0) throw new Error("Record JSON missing 'states' (need at least the initial state)");

  const built = await apiPost("/api/build_timeline", { state0, actions: actionsIn });
  if (!built || !Array.isArray(built.timeline)) throw new Error("Invalid build_timeline response");

  actions = built.actions.map((a) => Number(a));
  if (evalsInRaw) {
    evals = evalsInRaw.map((e) => {
      if (!e) return null;
      return { q: Number(e.q), visits: Number(e.visits), sims: Number(e.sims) };
    });
  } else {
    evals = Array(actions.length).fill(null);
  }
  if (evals.length < actions.length) evals = evals.concat(Array(actions.length - evals.length).fill(null));
  if (evals.length > actions.length) evals = evals.slice(0, actions.length);
  timeline = built.timeline.map((info, idx) => {
    const a = idx === 0 ? null : actions[idx - 1];
    return { info, lastAction: a === -1 ? null : a };
  });
  liveInfo = timeline[timeline.length - 1].info;
  lastAction = timeline[timeline.length - 1].lastAction;
  replayIndex = 0;
  applyMeta(obj.meta);
  setStatus(`Loaded record (${actions.length} plies)`, "ok");
}

async function onUploadChange() {
  const file = uploadEl.files && uploadEl.files[0];
  if (!file) return;
  busy = true;
  stopReplayTimer();
  try {
    const text = await file.text();
    const obj = JSON.parse(text);
    await loadRecordFromObject(obj);
    replayMode = true;
  } catch (e) {
    setStatus(`Error: ${e.message}`, "danger");
  } finally {
    uploadEl.value = "";
    busy = false;
    redraw();
  }
}

function wireUI() {
  newGameBtn.addEventListener("click", () => newGame());
  passBtn.addEventListener("click", () => applyAction(-1));
  aiStepBtn.addEventListener("click", () => aiMove());

  enterReplayBtn.addEventListener("click", () => setReplayMode(true));
  exitReplayBtn.addEventListener("click", () => setReplayMode(false));
  downloadBtn.addEventListener("click", () => downloadRecord());
  uploadEl.addEventListener("change", () => onUploadChange());

  replayStartBtn.addEventListener("click", () => replayTo(0));
  replayPrevBtn.addEventListener("click", () => replayGo(-1));
  replayNextBtn.addEventListener("click", () => replayGo(1));
  replayEndBtn.addEventListener("click", () => replayTo(timeline.length - 1));
  replayPlayBtn.addEventListener("click", () => toggleReplayPlay());

  document.addEventListener("keydown", (e) => {
    if (!replayMode) return;
    if (e.key === "ArrowLeft") replayGo(-1);
    if (e.key === "ArrowRight") replayGo(1);
    if (e.key === "Home") replayTo(0);
    if (e.key === "End") replayTo(timeline.length - 1);
    if (e.key === " ") {
      e.preventDefault();
      toggleReplayPlay();
    }
  });
}

async function bootstrap() {
  buildBoard();
  wireUI();
  await newGame();
}

bootstrap().catch((e) => setStatus(`Error: ${e.message}`, "danger"));
