# SPEC：Othello/Reversi AI（Bitboard + MCTS/UCT）

> 目标：实现一个可在命令行对弈的奥赛罗（Othello/Reversi）AI，核心搜索用 **MCTS（Monte Carlo Tree Search）+ UCT**，底层规则与走法生成用 **bitboard（两个 64-bit 整数）** 提速。

---

## 1. 范围与目标

### 1.1 Must-have（必须实现）
- 完整奥赛罗规则：合法落子、翻转、无法落子则 **pass**、终局判断、计分胜负。
- 8x8 棋盘，支持黑白双方。
- 位棋盘（bitboard）表示与高效走法生成（legal moves）。
- MCTS（UCT）决策：
  - 支持按 **时间预算**（例如每步 0.2s / 1.0s）或按 **迭代次数** 搜索。
  - 返回合法走法；若无合法走法则返回 PASS。
- CLI：
  - 人类 vs AI
  - AI vs AI
  - 显示棋盘、输入坐标（如 `c4`），支持 `pass`（仅当无合法走法时允许）。
- 测试（pytest）：覆盖规则、走法生成、翻转正确性、PASS/终局、MCTS 返回合法走法。

### 1.2 Nice-to-have（可选增强）
- “重”rollout（启发式/偏好角点）或浅层评估函数（mobility/corners/棋盘权重）。
- 置换表（transposition table）/ 简单缓存 legal moves。
- 开局随机性（同分支打破平局）。

### 1.3 Non-goals（不做）
- GUI/网页端
- 神经网络训练（AlphaZero 风格）
- 多线程并行 MCTS（后续再加）

---

## 2. 规则定义（必须一致）

### 2.1 坐标系统（CLI & 内部统一）
- 列：`a`~`h`（从左到右）
- 行：`1`~`8`（从下到上）
- `a1` 为左下角，`h8` 为右上角。
- CLI 展示时：第 8 行在最上方打印，第 1 行在最下方打印（类似国际象棋坐标显示）。

### 2.2 开局布局（标准奥赛罗）
- 黑先行。
- 初始 4 子位于中心：
  - **黑**：`d5`, `e4`
  - **白**：`d4`, `e5`
- 初始黑方合法步应为：`c4`, `d3`, `e6`, `f5`（写测试锁定）。

### 2.3 合法落子 & 翻转
- 一步必须在至少一个方向上形成“夹子”：新落子与己方已有棋子之间夹着连续对方棋子（8 个方向：水平/垂直/对角线）。
- 该步造成的所有被夹住棋子 **必须翻转**。
- 若当前玩家无任何合法步，则必须 PASS；若有合法步则不得 PASS。
- 当双方都无法落子时终局（可能未下满 64 格）。

> 规则依据：世界奥赛罗联盟（WOF）官方规则中对“黑先”“无步则让对手继续”“双方都不能走则结束”“被夹子必须翻转”等描述。 :contentReference[oaicite:0]{index=0}

---

## 3. 技术选型与工程约束

- 语言：Python 3.11+
- 依赖：
  - Must-have：仅标准库（`dataclasses`, `typing`, `random`, `time`, `argparse`）
  - Test：`pytest`
- 性能目标（软目标）：
  - 每步 0.2s~1.0s 时间预算下，MCTS 能跑到足够多 rollout（取决于机器）。
  - 走法生成与落子翻转必须是 bit 操作主导，避免 2D 数组逐格扫描。

---

## 4. 代码结构（建议仓库布局）

```

othello_mcts/
pyproject.toml
README.md
othello/
**init**.py
constants.py
coords.py
bitboard.py
game.py
mcts.py
heuristics.py        # optional（可先做空实现）
cli.py
tests/
test_coords.py
test_rules_initial.py
test_moves_and_flips.py
test_pass_and_terminal.py
test_mcts_smoke.py

````

---

## 5. 数据结构与接口（必须实现）

### 5.1 常量
- `BLACK = 1`
- `WHITE = -1`
- `FULL_MASK = (1 << 64) - 1`
- 文件列掩码（bitboard）：
  - `FILE_A = 0x0101010101010101`
  - `FILE_H = 0x8080808080808080`
  - `NOT_FILE_A = FULL_MASK ^ FILE_A`
  - `NOT_FILE_H = FULL_MASK ^ FILE_H`

### 5.2 坐标转换（`coords.py`）
提供以下函数（带类型标注）：
- `coord_to_index(coord: str) -> int`
  - 输入 `c4`/`C4`，输出 0..63（其中 `a1`=0, `b1`=1, ..., `h1`=7, `a2`=8 ...）
- `index_to_coord(i: int) -> str`
- `index_to_bit(i: int) -> int`（返回 `1 << i`）
- `bit_to_index(bit: int) -> int`（bit 是单 bit，返回其 index）

错误处理：
- 非法坐标抛 `ValueError`。

### 5.3 游戏状态（`game.py`）
用 dataclass（建议 `slots=True`）：
```python
@dataclass(slots=True, frozen=True)
class State:
    black: int  # bitboard
    white: int  # bitboard
    to_move: int  # BLACK or WHITE
````

必须提供：

* `initial_state() -> State`
* `count_discs(state: State) -> tuple[int, int]`  # (black_count, white_count)
* `occupied(state) -> int`
* `empty(state) -> int`
* `legal_moves(state: State) -> int`

  * 返回一个 bitboard：所有可落子位置为 1
* `legal_actions(state: State) -> list[int]`

  * 返回 action 列表：落子用 `0..63`，PASS 用 `-1`
  * 如果 `legal_moves == 0` 且对手也无步 => 终局，返回空列表（或仅供 `is_terminal` 判断）；推荐：`is_terminal` 优先判断。
* `apply_action(state: State, action: int) -> State`

  * action= -1 表示 PASS（仅当当前无合法落子时允许，否则抛错）
  * action= 0..63：必须合法，否则抛错
* `is_terminal(state: State) -> bool`

  * 当双方都无合法走法或棋盘已满时 True
* `winner(state: State) -> int | None`

  * 终局才可调用；返回 BLACK/WHITE；平局返回 None

---

## 6. Bitboard 走法生成与翻转（`bitboard.py`）

### 6.1 位布局（必须严格按本 SPEC）

* bit index 0 = `a1`（左下）
* index 每 +1 向右移动一格；每 +8 向上移动一行。

### 6.2 方向 shift（核心）

实现 8 个方向 shift（输入 bitboard，输出 shifted bitboard），并处理列边界防止“穿墙”：

* East（→）：`(bb & NOT_FILE_H) << 1`
* West（←）：`(bb & NOT_FILE_A) >> 1`
* North（↑）：`(bb << 8) & FULL_MASK`
* South（↓）：`bb >> 8`
* NE：`(bb & NOT_FILE_H) << 9`
* NW：`(bb & NOT_FILE_A) << 7`
* SE：`(bb & NOT_FILE_H) >> 7`
* SW：`(bb & NOT_FILE_A) >> 9`

> 这种“shift + mask 防止跨列”的 bitboard 思路是常见实现方式。 ([HansHQ][1])

### 6.3 生成合法落子（重要：要快）

函数签名：

* `gen_legal_moves(player: int, opp: int) -> int`

约定：

* `player` = 当前走子方 bitboard
* `opp` = 对手 bitboard
* `empty = FULL_MASK ^ (player | opp)`

算法（方向循环，固定迭代 5~6 次展开）：

* 对每个方向：

  1. `t = shift(player) & opp`
  2. 重复 5 次：`t |= shift(t) & opp`
  3. `moves |= shift(t) & empty`

说明：

* 8x8 盘面同方向最多连续夹 6 个子，固定少量迭代即可（避免 while）。

### 6.4 计算翻转集合（apply move 用）

函数签名：

* `calc_flips(move_bit: int, player: int, opp: int) -> int`

要求：

* 对 8 方向分别扫描：

  * 从 `move_bit` 往外走一格：如果不是 opp 则该方向 flips=0
  * 连续吃 opp，直到遇到 player 则翻转中间所有；若遇到 empty/出界则 flips=0
* 返回所有方向 flips 的 OR。

落子：

* `player2 = player | move_bit`
* `player2 ^= flips`
* `opp2 = opp ^ flips`

---

## 7. MCTS（UCT）实现（`mcts.py`）

### 7.1 术语与节点统计

实现 `Node`：

* `state: State`
* `parent: Node | None`
* `children: dict[int, Node]`  # action -> child
* `untried_actions: list[int]`
* `N: int`  # visits
* `W: float`  # total reward（累计回报）

**关键约定（强制）**：
`W/N` 表示“**该节点的 player_just_moved** 的胜率/收益期望”。

其中：

* `player_just_moved(node) = -node.state.to_move`

  * 因为轮到 `to_move` 走，上一手一定是对手刚走完。
* 根节点同样用此定义（等价于“假想上一手由对手走完”），不影响选择。

### 7.2 UCT 选择公式（Selection）

对父节点 `node` 的每个子节点 `child`，计算：

* `Q = child.W / child.N`（child 的 player_just_moved = node.state.to_move）
* `U = c * sqrt( ln(node.N) / child.N )`
* `UCT = Q + U`

选择 `UCT` 最大的 child。

> MCTS 的 4 步（Selection/Expansion/Simulation/Backpropagation）与 UCT（UCB1 applied to trees）公式可参考通用定义。 ([Wikipedia][2])

参数：

* `c` 默认 `sqrt(2)` 或 `1.4`（可 CLI 配置）。

### 7.3 Expansion

* 若 node 非终局且 `untried_actions` 非空：

  * 随机取一个 action
  * `next_state = apply_action(node.state, action)`
  * 新建 child node，加入 `children`

### 7.4 Simulation（Rollout）

必须提供至少一种 rollout 策略：

* `random`：从当前 state 开始，直到终局，每步在合法 actions 中随机选择（若仅 PASS 则 PASS）。

可选增加：

* `random_with_bias`：优先角点（`a1,a8,h1,h8`）> 边 > 内部。

终局 reward 计算：

* 得到 `winner_state`（BLACK/WHITE/None）
* 对于任意 node，在 backprop 时计算它的 reward：

  * 若平局：`0.5`
  * 若 `winner == player_just_moved(node)`：`1.0`
  * 否则：`0.0`

### 7.5 Backpropagation

从 leaf 往上迭代到 root：

* `node.N += 1`
* `node.W += reward(node)`（按 7.4 的 winner 相对 player_just_moved 计算）

### 7.6 最终落子选择（Final Move）

从 root 的 children 中选：

* 默认：访问次数 `N` 最大的 action（更稳定）
* 可选：胜率 `W/N` 最大（更激进）

### 7.7 搜索入口 API

实现：

* `def mcts_best_action(state: State, *, time_limit_s: float = 0.5, iter_limit: int | None = None, c: float = 1.4, seed: int | None = None, rollout: str = "random") -> int`

规则：

* 若 `is_terminal(state)`：返回 `-1` 或抛错（推荐抛 `ValueError`）。
* 若仅有 PASS：返回 `-1`。
* 必须保证返回 action 合法。

---

## 8. CLI 规格（`cli.py`）

### 8.1 命令

提供模块运行方式：

* `python -m othello.cli play [options]`

Options（建议）：

* `--black {human,mcts}`
* `--white {human,mcts}`
* `--time 0.5`（每步时间预算）
* `--iter 0`（>0 则按迭代次数限制；0 表示不用 iter_limit）
* `--seed 0`
* `--rollout {random,bias}`

### 8.2 交互

* 打印棋盘（带坐标轴）。
* 轮到 human：

  * 输入 `c4` 这类坐标
  * 或输入 `pass`
* 若玩家有合法落子却输入 `pass`：提示错误并重输
* 若输入非法坐标或非法落子：提示错误并重输
* 终局输出：

  * 黑白子数
  * 胜者/平局

---

## 9. 测试与验收（pytest）

### 9.1 单元测试用例（必须）

1. **坐标转换**

   * `coord_to_index("a1")==0`, `coord_to_index("h8")==63`
   * `index_to_coord(coord_to_index(x)) == x.lower()`

2. **初始局面合法步**

   * `initial_state()` 下：

     * `to_move == BLACK`
     * black 合法步集合 == `{c4,d3,e6,f5}`（从 bitboard 转回坐标比对）

3. **落子翻转正确**

   * 初始局面黑下 `c4`：

     * 黑子数=4，白子数=1
   * 下一手白方合法步应包含（按官方示例）：`c3, c5, e3`（可精确比对集合）。 ([World Othello Federation][3])

4. **PASS 规则**

   * 构造一个 state：当前方无合法步、对手有合法步：

     * `legal_actions(state) == [-1]`
     * `apply_action(state, -1)` 成功且切换 `to_move`

5. **终局判断**

   * 构造双方都无合法步的局面：

     * `is_terminal(state) == True`
     * `winner(state)` 返回正确胜者或 None

6. **MCTS smoke test**

   * 初始局面跑 `mcts_best_action(... time_limit_s=0.05, seed=0)`：

     * 返回 action 属于合法 actions
   * 若局面仅 PASS：

     * 返回 -1

### 9.2 验收标准（Definition of Done）

* `pytest -q` 全绿
* CLI 可完整对弈到终局，无非法翻转/非法落子/卡死
* MCTS 在任意局面都只走合法步（或 PASS）

---

## 10. README 最低内容（必须）

* 如何安装与运行：

  * `python -m othello.cli play --black human --white mcts --time 0.5`
* 坐标规则说明（a1 左下）
* MCTS 参数说明（time/c/rollout/seed）
* 已知限制（例如：纯随机 rollout 强度有限）

---

## 11. 参考（仅用于实现时核对概念/规则）

* 世界奥赛罗联盟官方规则（黑先、无步则让对手继续、双方无步终局、翻转规则）。 ([World Othello Federation][3])
* MCTS 的四步骤与 UCT 公式（概念与符号）。 ([Wikipedia][2])
* bitboard shift + mask 的实现思路（避免跨列穿墙）。 ([HansHQ][1])

```

如果你希望这个 SPEC 再“更像 codex 工单”，我也可以把每个文件拆成更细的 **函数清单 + 伪代码段 + TODO checklist**（但不改变上面的接口与验收用例）。
::contentReference[oaicite:7]{index=7}

[1]: https://www.hanshq.net/othello.html?utm_source=chatgpt.com "Othello for Desktop, Mobile and Web: an AI and GUI Exercise"
[2]: https://en.wikipedia.org/wiki/Monte_Carlo_tree_search?utm_source=chatgpt.com "Monte Carlo tree search"
[3]: https://www.worldothello.org/about/about-othello/othello-rules/official-rules/english "English :: World Othello Federation"

