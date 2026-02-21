# Skill: Othello/Reversi（Bitboard + MCTS/UCT）CLI-first → Replay/Web → Multi-backend Benchmark/Tournament

## 何时使用

- 需要实现/扩展一个可玩、可测、可复现的奥赛罗 AI（bitboard 规则引擎 + MCTS/UCT）。
- 需要先把 CLI/TUI 跑通，再做回放/网页端，并可接入多个后端（Python / Numba / OCaml）做公平对比。

## 总体流程（经验顺序）

1) **锁定规格**：坐标系、开局、PASS/终局规则、胜负计分、bitboard 的 bit index 方向（`a1=0`）。
2) **先做 Model（规则引擎）**：bitboard shift、合法走法、翻转（flips）、apply、终局判断。
3) **用 pytest 锁死关键样例**：开局合法步、落子翻转、PASS、终局 winner、坐标转换 round-trip。
4) **再做 AI（MCTS/UCT）**：保证任何局面返回“合法走法或 PASS”；先纯 random rollout，再加 bias。
5) **CLI/TUI 先跑通**：人机/机机对弈、错误输入处理、保存/加载记录、回放。
6) **记录格式一次设计到位**：动作序列 + 每步 eval（Q/visits/sims）+ 可重建状态时间线。
7) **性能后端可选化**：Python baseline 不依赖第三方；Numba/OCaml 通过“可用性检测 + 统一接口”接入。
8) **Benchmark & Tournament**：同一时间预算对比 rollouts/s 与胜率，输出 HTML 报告 + JSON 原始数据。
9) **最后才做 Web View**：只做“加载/回放/展示 eval”，不要把规则或搜索逻辑搬到前端。

## MVC 分层（避免返工）

- **Model**：`coords/bitboard/game`（坐标、移位、合法走法、翻转、状态转换、终局/winner）。
- **Controller**：`engines/mcts_search`（统一搜索入口）、`cli/web api`（交互与路由）。
- **View**：
  - CLI/TUI：棋盘渲染 + 输入解析 + 状态提示。
  - Web：加载 record、回放控制（步进/播放/跳转）、显示每步 eval。

关键经验：**AI/后端优化永远不应改变规则引擎的语义**；所有端（CLI/Web/后端）共享同一套 Model。

## 规则与位运算的坑（高频）

- **坐标/索引方向反了**是最常见 bug：必须统一 `a1=0`、向右 `+1`、向上 `+8`，打印时 8→1。
- shift 方向必须带列 mask（防“穿墙”），否则合法步/翻转会出现幽灵棋。
- PASS 规则：**只有当本方无合法步时才允许 PASS**；双方都无步即终局（可能未下满）。
- `apply_action` 一定要：
  - 检查合法性；
  - 正确计算 flips；
  - 同步更新双方 bitboard；
  - 切换 `to_move`。

## MCTS/UCT 的坑（统计语义要一致）

- 明确约定：`W/N` 表示 **player_just_moved**（`-state.to_move`）的期望得分。
- reward 一致化：win=1、draw=0.5、loss=0（从 node 的 `player_just_moved` 视角）。
- UCT 计算：父 `ln(node.N)`，子 `child.N` 不能为 0（通常 expansion 后至少 1；未访问可特殊处理）。
- 最终落子建议默认按 **visit 最大**，比按胜率更稳定。
- `iter=0` 应明确含义：**不使用 iter_limit**（纯 time budget），避免“默认 0 导致完全不搜”。

## 复现性与对比公平

- seed 必须可控：建议按 ply/game 做偏移（例如 `seed + ply` 或 `seed + game_id * 10000`）。
- Numba/OCaml 要 **warm-up**：
  - Numba 首次编译很慢；
  - OCaml 首次 build 可能触发编译；
  - Benchmark/Tournament 前做一次短搜索预热，避免污染数据。
- “同时间预算”应包含所有开销（包括 subprocess/序列化），否则对比不公平。
- 小时间预算下要注意“时间检查粒度”导致的 overshoot（尤其是 tight loop/原生后端）。

## Benchmark/Tournament（可复用套路）

- 先测 rollouts/s（同局面、同 rollout、同 time）→ 再打比赛看胜率。
- Tournament：pairing 需要 **互换先后手**；输出：
  - standings（W-D-L、score%）
  - pairwise matrix（期望得分% + 详细 W-D-L）
  - raw JSON（可复查每盘动作序列与统计）
  - HTML 报告（便于分享）

## 测试与运行的“环境坑”

- `pytest` 与 `python -m pytest` 在不同环境下可能导致 import 行为不同。
  - 如果遇到 `ModuleNotFoundError: othello`，优先用 `python -m pytest` 验证；
  - 必要时在 `tests/conftest.py` 里把 repo root 加进 `sys.path`，保证 `pytest` 直接运行也可收集测试。

## 交付建议（减少后续改动）

- Record 里把“回放需要的一切”存全：
  - `actions[]`（含 PASS=-1）
  - `evals[]`（每步 Q/visits/sims，可为 None）
  - `state0` 或能重建的初始 state + 元信息（time/engine/seed/rollout）
- Web 回放**不要在 JS 里复写规则**：让后端提供 timeline rebuild（避免两套规则不一致）。

## 常用命令（模板）

- 测试：`python -m pytest -q`
- CLI 对弈：`python -m othello.cli play --black human --white mcts --time 0.2 --engine python`
- Benchmark：`python -m othello.bench --time 1.0 --repeat 5 --rollout bias`
- Tournament 报告：`python -m othello.tournament --time 0.1 --games 50 --rollout bias --out reports/engine_tournament_0.1s_50.html --json reports/engine_tournament_0.1s_50.json`
- Web：`python -m othello.web`

