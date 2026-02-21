# 奥赛罗（Othello / Reversi）— Bitboard + MCTS/UCT（CLI/TUI + 回放 + Web）

一个可在命令行对弈的奥赛罗 AI：规则引擎用 **bitboard（两个 64-bit 整数）**，决策用 **MCTS（UCT）**。同时提供可选的 `numba` / `ocaml` 后端做加速、基准测试和同时间预算的对战报告（HTML）。

## 运行

测试（推荐用 `python -m pytest`，避免某些环境下 `pytest` 直接运行的导入问题）：

```bash
python -m pytest -q
```

人类 vs AI：

```bash
python -m othello.cli play --black human --white mcts --time 0.5 --engine python
```

AI vs AI：

```bash
python -m othello.cli play --black mcts --white mcts --time 0.2 --rollout bias --seed 0
```

对弈中的常用交互命令：

- `<coord>`：如 `c4`（落子）
- `pass`：仅当无合法步时允许
- `moves`：列出合法走法
- `undo [n]`：悔棋
- `history`：显示简要谱
- `replay`：进入回放模式
- `save <path>` / `load <path>`：保存/加载记录
- `help` / `quit`

回放已保存的记录：

```bash
python -m othello.cli replay game.json
```

Web UI（加载记录 + 回放控制 + 显示每步评估）：

```bash
python -m othello.web
```

## 坐标系统

- 列：`a`..`h`（从左到右）
- 行：`1`..`8`（从下到上）
- `a1` 为左下角，`h8` 为右上角

棋盘打印时第 8 行在最上方，第 1 行在最下方（类似国际象棋坐标显示）。

## MCTS 参数（CLI / Web 通用）

- `--time`：每步时间预算（秒）
- `--iter`：每步迭代次数上限；`0` 表示**不启用迭代上限**（仅按 `--time` 计时）；当 `>0` 时会覆盖 `--time`
- `--c`：UCT 探索常数（默认 1.4）
- `--seed`：随机种子（用于复现）
- `--rollout`：`random` 或 `bias`（角 > 边 > 内部）
- `--engine`：`python`（默认）/ `numba` / `ocaml`
  - `python`：仅标准库
  - `numba`：需要安装 `numba`
  - `ocaml`：需要系统里有 `dune` + `ocamlopt`；首次调用会自动 build

对弈/回放记录里会存每一步的评估（若该引擎返回统计）：`Q/visits/sims`。

- `Q`：该步被选择时，对“选择该步的玩家”的期望得分（胜=1，平=0.5，负=0）
- `visits`：该步对应子节点访问次数
- `sims`：本次搜索总模拟次数（rollouts）

## Benchmark（速度：sims/s）

```bash
python -m othello.bench --time 1.0 --repeat 5 --rollout bias
```

## 三引擎同时间预算对战（输出 HTML 报告）

```bash
python -m othello.tournament --time 0.05 --games 10 --rollout bias --out reports/engine_tournament.html --json reports/engine_tournament.json
open reports/engine_tournament.html
```

## 已知限制

- rollout 仍然较简单（random / 轻量 bias），强度有限；可以在此基础上加入更“重”的启发式/评估函数再提升。
- `ocaml` 后端目前是每步 subprocess 调用（而不是常驻服务），在极小时间预算下会更受调用开销影响；适合中等预算和做性能对比/验证。
