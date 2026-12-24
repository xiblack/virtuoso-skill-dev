# Virtuoso SKILL Forge — Cadence Virtuoso SKILL 开发与验证技能

一个开源的 agent skill，用于通过
[virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
**编写并 live 验证 Cadence Virtuoso SKILL**。

仓库：<https://github.com/xiblack/virtuoso-skill-dev>（MIT）。

它让 AI coding agent 用可重复的闭环工作：

```text
查询目标安装的 API → 编写源码 → 编写测试 → 静态检查
→ 载入 live CIW → 结构化 PASS/FAIL 证据 → 修复 → 重跑
```

这不只是一段提示词。技能包内含一个小型 Virtuoso 内测试 harness 和一个独立
Python runner，复用你已经配置好的 bridge 连接；不需要 MCP server、SaaS 服务
或额外的 Python 依赖。

## 功能说明

| 功能 | 命令 / 入口 | 说明 |
|---|---|---|
| 离线静态检查 | `scripts/skilldev.py check FILE...` | 检查括号、字符串、块注释是否闭合、顶层 `procedure` 是否重名，并警告 `exit`、GUI form、删除、shell、仿真等危险调用；不连接 Virtuoso。 |
| 真实 Virtuoso 测试 | `scripts/skilldev.py test SOURCE TESTS` | 通过 `virtuoso-bridge-lite` 上传 runtime、源码和测试到目标 CIW，加载后逐个运行 `vsdevTest` 并返回 PASS/FAIL。 |
| 结构化报告与退出码 | `--json` | 输出 `status`、`run_id`、`summary`、`results`、`error`、`uncertain`、`cleanup` 等；退出码 `0/1/2` 区分通过、失败和无结论错误。 |
| 技能自查询 | `scripts/skill_help.py --list`、`<name>`、`--search <text>` | 离线查询本 skill 的 CLI、harness 函数、签名、功能、示例、注意事项与文档位置；搜索 `SKILL.md`、`README.md`、`references/`。 |
| SKILL API 查询 | `scripts/api_lookup.py <name>` | 查询本地安装的 IC 6.1.7 API Finder 加密快照中的函数语法和说明；公开包**不带 Finder 数据**，首次使用需自行上传或从虚拟机安装；缺失或版本不同时再查 CIW Finder。 |
| 测试 harness | `vsdevTest` / `vsdevRun` / `vsdevEqual` 等 | 在 Virtuoso 内注册、执行、断言并生成逐测试记录。 |
| 通用 SKILL 规范 | 本文“通用 SKILL 操作流程” / `references/universal-sop.md` | 范围授权、只读盘点、默认参数、写前校验、check-before-save、读回验证、回滚、超时不确定态、证据交付。 |
| 可调用函数库封装规范 | `references/api-packaging.md` | 加载只定义函数；显式形参和 `@optional` 默认值；参数校验；结构化返回；文件头与 README 模板。 |
| 任意 Agent 安装 | `scripts/install-for-agent.sh <skills-dir>` | 按 Agent Skills 目录规范复制技能；不覆盖已有安装；不包含 API Finder 数据。 |
| 示例与测试 | `examples/`、`tests/` | 自带 clamp（6 个 live 测试）与只读 db-read（2 个 live 测试）示例，以及 20 个离线测试。 |

## 简易操作说明

1. **取得技能包**：放入某个 Agent Skills 宿主的 skills 目录，或用
   `git clone https://github.com/xiblack/virtuoso-skill-dev.git "<skills-dir>/virtuoso-skill-dev"`。
   也可以进入仓库后运行
   `sh scripts/install-for-agent.sh "<skills-dir>"`。宿主文档确认目录名；
   重新加载宿主的 skill 列表。
2. **设置解释器**：
   ```sh
   export SKILL_DIR="/绝对路径/skills/virtuoso-skill-dev"
   export PYTHON="/有 virtuoso_bridge 的解释器"   # 例如工作区 .venv/bin/python
   ```
3. **先问技能本身**：
   ```sh
   "$PYTHON" "$SKILL_DIR/scripts/skill_help.py" --list
   "$PYTHON" "$SKILL_DIR/scripts/skill_help.py" vsdevTest
   ```
4. **安装 API Finder（可选；公开包不带数据）**：
   - 自行上传（目录或 `.enc` 快照）：
     ```sh
     "$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" install \
       --from-dir /path/to/uploaded/doc/finder/SKILL
     ```
   - 从 Docker/虚拟机寻找并安装：
     ```sh
     "$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" discover
     "$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" install --from-docker
     ```
     多个候选时会列出 `容器:路径`；用 `--from-docker <容器> --container-path
     <路径>` 指定。安装结果写入本机 skill 的 `api-finder/`（已被 `.gitignore`
     忽略），不会修改公开仓库。
   - 安装后查询：
     ```sh
     "$PYTHON" "$SKILL_DIR/scripts/api_lookup.py" schCheck
     ```
   - 尚未安装、目标版本不同或查不到时，回退目标 CIW 的 SKILL API Finder
     （IC 6.1.7：`Tools → Finder`，命令行 `cdsFinder`）或已安装文档、`skill-find` /
     `skill-info` / `doc-search`。
5. **源码与测试分文件**：`source.il` 只定义函数，`source_tests.il` 使用
   `vsdevTest(name fn)` 注册测试；不要放进顶层副作用或 GUI 表单。
6. **先静态检查**：
   ```sh
   "$PYTHON" "$SKILL_DIR/scripts/skilldev.py" check source.il source_tests.il
   ```
7. **再在真实 Virtuoso 中测试**：
   ```sh
   "$PYTHON" "$SKILL_DIR/scripts/skilldev.py" test source.il source_tests.il --json
   ```
   退出码 `0` 表示通过，`1` 表示检查或测试失败，`2` 表示没有测试结论的
   连接/加载/协议错误。
8. **按证据处理**：静态错误先修文件；加载错误看 `*Error*` 和行号；FAIL 看
   具体断言；超时或 `uncertain: true` 不要重试或清理，先检查 CIW、核对原请求。
   无论写代码还是改设计，都遵循下文通用约束和领域 SOP；`check` 通过不等于
   live 功能通过，更不等于电气签核。

<a id="universal-skill-operation-workflow-any-skill"></a>
## 通用 SKILL 操作流程（适用于任意 SKILL）

本节是通过本 skill 交付的任何 SKILL 的通用契约，包括一次性表达式、可复用
函数库、schematic/layout 自动化，或线网标签改名之类的领域专用包。领域 SOP
（例如线网标签 runbook）是这一契约的**实例**，不得削弱它。写代码或准备加载
任何交付物之前都要读，不要只在发布自带示例时才读。面向 agent 的检查清单
见 [`references/universal-sop.md`](references/universal-sop.md)。

### A. 通用约束

1. **范围与授权优先。** 说明确切授权的 library/cell/view、操作、是只读还是
   修改，以及验收标准。不要只因 bridge 可达就超出既定目标。修改操作缺少范围
   时，先询问或保持只读。
2. **确认实际目标和版本。** 检查 live 连接，记录 Virtuoso 版本、bridge/profile
   和 library/cell/view；确认所选 CIW 属于预期的进程。每次调用 API 时，如果
   已用 `scripts/api_finder_store.py install` 安装了本地 API Finder 快照且匹配
   目标版本，**优先使用该快照**并通过 `scripts/api_lookup.py` 在内存中解密
   查询（公开仓库不携带 Finder 数据或 `.fnd`）。尚未安装、版本不同或查不到
   名字时，查询目标 CIW 的 SKILL API Finder（IC 6.1.7：
   `Tools → Finder`；`cdsFinder`）。复制其确切拼写和语法，再用已安装文档或
   live 测试确认。查询流程以及函数和关键字的区别见
   [api-finder-first.md](references/api-finder-first.md)。实际安装文档和版本
   优先于对签名的记忆。
3. **先只读，后写入。** 用不修改对象的查询盘点名字、类型、数量、归属和当前
   状态；写前建立输入对应关系，并对照盘点结果检查冲突和遗漏。不要只凭名字
   或旧示例猜测。
4. **只修改自己拥有的对象。** 探索性操作或修改状态时优先使用 scratch/专用
   CIW。重要数据要记录备份/恢复路径。拒绝大范围 delete/reset/cleanup；只移除
   自己创建的临时对象。
5. **不要让 `load` 隐藏副作用。** 可复用库加载时只定义 procedure，不得改名、
   保存、删除、启动或运行仿真。一次性脚本只能在被明确调用并清楚标注时执行
   操作。
6. **没有隐藏输入。** 每个可配置输入都是形参。尾部默认值用
   `@optional (name default)`，并在签名和文档中显示。不要从未声明的全局变量
   读取操作状态。危险选项要使用安全默认；绝不能把隐式合并/删除当作默认行为。
7. **修改前校验。** 打开/编辑前检查非空字符串、列表结构、重复 key、冲突目标
   和布尔开关。不能确定的输入要拒绝，不要猜。返回结构化报告
   （changed/missing/check 计数等），不要只返回 `t`/`nil`。
8. **写前读，存前查。** 修改数据库时先在内存中修改，运行适用的领域检查
   （`schCheck`、`dbCheck` 或文档中的等价检查），只有检查无错误才保存。明确
   说明函数是否保存；检查或保存失败时保留原来的持久状态并报告失败。
9. **关闭所有打开的对象，且不要丢失错误。** 无论成功还是错误路径都要关闭
   cellview。如果 close/reset 会清掉 `errset.errset`，关闭前先保存原始错误
   对象，关闭后再重新抛出其消息。测试要检查错误文本，不只是检查“是否报错”。
   不要用 `t`/`nil` 掩盖部分失败。
10. **写后验证。** 读回对象，与写前盘点比较：名字/数量、连接关系、参数和检查
    状态。`dbSave` 的返回值本身不是达成预期结果的证明。在报告/证据中保留
    预期值和实际值。
11. **计划回滚。** 修改前要记录逆操作或恢复点。如果没有精确的逆操作，要说明。
    不要在没有恢复路径时声称“安全”；不要把失败的回滚包装成成功报告。
12. **不确定不是失败，也不是重试触发器。** 超时或回包丢失可能意味着操作已经
    执行。不要重发、关闭对话框、purge session、重启 daemon 或更换目标来“解卡”。
    应先停止、用旁路方式检查并核对，然后与用户决定。
13. **尊重单一全局命名空间。** 公共函数和 helper 使用有辨识度的项目前缀；不要
    使用 `vsdev*`（本 harness 保留）或常见名字。说明名称冲突和重新加载行为。
    可复用文件必须可以安全加载到目标 CIW。
14. **在正确的层次证明行为。** 离线分隔符/静态检查、真实 Virtuoso 上的 live
    功能测试，以及电气/PDK 检查是三个不同层次：分别报告；绿色测试只证明它
    在该安装上执行过的断言。不要把语法/功能测试说成电气签核。
15. **证据与交接是交付的一部分。** 记录目标/版本、命令或 run ID、输入/默认值、
    前后值、check 计数、失败和恢复方法。不要将 secrets、token、私有 PDK 数据
    放进公开文档或证据。每份交付物包括：
    - 源码文件头：用途、加载命令、公开签名/默认值、参数规则、返回字段、
      副作用/安全规则，以及带注释的最小示例；
    - README 的参数/默认值表和带注释的调用示例；
    - 恢复/撤销说明，以及离线/live 测试命令和结果。

### B. 编写/审查流程（开发者或 agent）

1. **定义范围与验收标准。** 先写下目标对象、允许的修改、非目标和通过/失败
   条件。决定交付物是测试、可复用库，还是两者。
2. **确认环境。** 检查 `virtuoso-bridge status`，确认连接的 Virtuoso 版本和
   文档可用性。不要擅自重新配置共享主机，或启动/停止它的 daemon。
3. **先验证 API。** 已安装匹配的本地快照时，用 `scripts/api_lookup.py`；
   否则先用 `scripts/api_finder_store.py install --from-docker` 或 `--from-dir`
   安装，或直接使用目标 CIW 的 SKILL API Finder。复制确切名称、参数顺序和
   返回值。Finder 不可用时用已安装文档或最小 live 探测；
   语法关键字（`procedure`、`let`、`when`、`@optional`）要在 SKILL Language
   参考或 live 编译中检查，不能只看函数索引。记录实际验证了什么；示例中没有
   不等于 API 不存在。文档可解析时，自动化可用 `skill-find` / `skill-info` /
   `doc-search`。详细流程和自带示例的名称审计见
   [api-finder-first.md](references/api-finder-first.md)。
4. **先设计 API，再实现。** 选择公开入口、必需形参、默认值、校验、报告字段、
   保存/关闭行为和撤销路径。helper 保留前缀；加载必须是被动的。
5. **把源码和测试分开写。** 测试注册命名用例并断言可观察行为。覆盖默认参数
   和覆盖参数、非法输入、no-op/部分情况、检查/保存失败路径和往返测试。
6. **先运行离线层。** `skilldev.py check` 是词法级门槛，不是编译器；任何 live
   调用前先修好报告的分隔符/字符串/重复问题。记录一个干净的静态结果不等于
   行为正确。
7. **在自有的 scratch fixture 上运行 live 测试。** 先做只读断言，再做修改测试。
   超时是按每次请求计的，不是按每个测试。确认往返后 fixture 已恢复，没有留下
   scratch library/cell/临时文件。
8. **对照本契约和领域 SOP 审查。** 检查上文的每条通用约束、错误消息保留、
   清理和剩余限制。领域增加的更强检查（例如网络/引脚冲突检测）应当写在该
   领域 SOP 中并有测试。
9. **记录并打包。** 交接前更新源码文件头、README 参数表、用法示例、撤销步骤
   和证据。签名或文档变更后重跑检查；重新构建并生成 release 包的校验和。

### C. 操作流程（在 live 设计上使用已有 SKILL）

1. **授权并隔离。** 确认目标 lib/cell/view 和修改范围；使用私有/scratch CIW，
   对重要数据保留备份/恢复点。
2. **加载并识别。** 在目标 CIW 加载 `.il`；确认可调用入口存在，记录文件/版本/
   hash。加载本身不得执行实际操作。
3. **只读盘点。** 查询对象的真实状态（名称、数量、类型、连接关系以及适用时的
   pin/port）。保存修改前状态用于比较。不要假设它与 README 示例一致。
4. **选择形参和默认值。** 构造精确的输入映射/列表。默认值属于契约；只能用文档
   中写明的值覆盖。对照盘点结果确认冲突和遗漏；除非部分修改是明确意图且已
   记录，否则使用 strict 模式。
5. **执行最小的已授权修改。** 只有文件级 wrapper 的 open/check/save/close 语义
   正是你需要的，才优先使用它。若 cellview 已经为编辑打开，就用该 `cv` 调用
   核心函数并显式保存。绝不能用重试掩盖错误。
6. **验证保存结果。** 读回并与修改前盘点和预期值比较；检查所有报告字段。确认
   函数是否保存，以及无关对象/pin 是否按文档保持不变。
7. **结果不对就回滚。** 应用文档中的逆操作，或恢复之前的 view/commit。回滚后
   重新验证。如果操作结果不确定或无法证明回滚成功，停止并请人决定。
8. **记录并清理。** 保留输入、报告、前后证据和版本。只移除自己拥有的临时
   对象/文件。清楚说明剩余风险或未验证的层次。

### D. 停止条件

在发修改请求前，如出现以下情况应停止：授权/目标不明确；live 连接、版本或文档
与假设不符；有对话框；超时预算不足以完成操作；或冲突无法通过明确记录的规则
解决。超时/回包丢失之后，停止发请求，直到核对清楚原始请求的结果。

对象和检查的细节使用对应领域 SOP（例如线网标签冲突规则和 `schCheck` 刷新）。
通用约束在每个领域仍然有效。

## 包内文件

| 路径 | 用途 |
|---|---|
| [`SKILL.md`](SKILL.md) | Agent 入口：工作流、安全规则、何时阅读哪个参考。 |
| [`scripts/skilldev.py`](scripts/skilldev.py) | 离线检查器和 live 测试 runner（CLI）。 |
| [`scripts/api_lookup.py`](scripts/api_lookup.py) | 在内存中解密并查询本机已安装的 SKILL API Finder 快照（`api-finder/`），或任意 `--finder-dir` `.fnd` 树。 |
| [`scripts/skill_help.py`](scripts/skill_help.py) | 离线查询本 skill 的 CLI、harness 函数、helper 和 Markdown 使用文档。 |
| [`scripts/api_finder_store.py`](scripts/api_finder_store.py) | `discover` / `install`（上传目录或 Docker VM）、重新加密、导出供本地维护。 |
| [`scripts/skilldev_runtime.il`](scripts/skilldev_runtime.il) | 在 Virtuoso 内加载的小型经典-SKILL harness。 |
| [`references/`](references/) | 语言注意事项、测试模式、runner 协议、live 证据。 |
| [`examples/clamp`](examples/clamp) | 纯 SKILL 示例，6 个 live 测试通过。 |
| [`examples/db-read`](examples/db-read) | 只读数据库示例，成功/错误路径均会清理。 |

公开仓库**不含 `api-finder/` 目录或任何 Finder 数据**；该目录由安装后的
`api_finder_store.py install` 在本机创建，并被 `.gitignore` 忽略。

## 环境要求

- 有已配置的
  [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
  连接，live 测试可访问 Cadence Virtuoso。离线 `check` 不需要 Virtuoso。
- Python 3.9 或更新版本，用于运行 runner。
- 执行脚本的解释器中要能导入 `virtuoso_bridge`（可在
  virtuoso-bridge-lite checkout 中用 `uv pip install -e .` 安装，或使用项目
  虚拟环境）。

内置流程已在 Virtuoso **6.1.7-64b** 上验证过；详见
[live-verification.md](references/live-verification.md)。它只使用很小的经典
SKILL 表面，所以也可以在新版本上尝试，但 live 层必须在实际使用的版本上重跑。

## Agent 兼容性与安装

本包遵循开放的 **Agent Skills** 目录约定：一个 skill 目录，根目录有
[`SKILL.md`](SKILL.md)（frontmatter 含 `name` 和 `description`），使用相对
资源路径，没有宿主专用 hooks、MCP 注册、UI 工具或聊天产品专属 API。agent 需要
能读文件、执行 shell 命令，并且 Python 3.9+ 中已安装 `virtuoso_bridge`，同时
有一套配置好的 bridge 连接。没有 skill loader 的 agent 也可以直接读取
`SKILL.md` 和本目录。实现 Agent Skills 的宿主会根据 description 自动发现它。

已测试宿主：**DeepSeek Harness（DSH）**。其他兼容 Agent Skills 的宿主（例如
Claude Code、Codex、Cursor、Gemini CLI）使用相同的目录内容与各自的文档化
skills 目录；本包没有逐个宿主实测。Python runner 和 SKILL harness 与操作系统
/宿主无关。

将整个目录（`scripts/`、`references/`、`examples/` 与 `SKILL.md` 同级）复制到
宿主的 skill 目录，文件夹命名为 `virtuoso-skill-dev`。示例路径（请核对宿主
文档）：

| 宿主 | skill 目录示例 | 其中的文件夹 |
|---|---|---|
| DeepSeek Harness | 工作区的 `.dsh/skills/` | `virtuoso-skill-dev/` |
| Claude Code | `.claude/skills/` 或 `~/.claude/skills/` | `virtuoso-skill-dev/` |
| 其他 Agent Skills 宿主 | 该宿主文档规定的目录 | `virtuoso-skill-dev/` |

如果 checkout 中的目录是 `skills/virtuoso-skill-dev`：

```sh
# 通用复制：把 <skills-dir> 换成宿主文档规定的目录。
mkdir -p "<skills-dir>"
cp -R skills/virtuoso-skill-dev "<skills-dir>/virtuoso-skill-dev"
```

如果本包被 clone 为独立仓库，仓库根目录就是 skill 目录；把它 clone 或复制到
`<skills-dir>` 下名为 `virtuoso-skill-dev` 的文件夹。如果宿主没有立即识别到
新 skill，重新加载 skill 列表。

```sh
git clone https://github.com/xiblack/virtuoso-skill-dev.git \
  "<skills-dir>/virtuoso-skill-dev"
```

在独立仓库中可以用通用安装脚本代替手工复制：

```sh
sh scripts/install-for-agent.sh "<skills-dir>"
# 示例：sh scripts/install-for-agent.sh "$HOME/.claude/skills"
```

安装脚本拒绝覆盖已有目标，会复制 `SKILL.md`、`README.md`、`LICENSE`、
`scripts/`、`references/`、`examples/`、`tests/`；它不携带 API Finder 数据。
它不依赖 Node、MCP 或某个特定 agent。

在下面的命令中把 `SKILL_DIR` 设置为安装后的目录：

```sh
export SKILL_DIR="/absolute/path/to/skills/virtuoso-skill-dev"
export PYTHON="python3"   # 或已配置的虚拟环境 .venv/bin/python
```

runner 有意不绑定某个虚拟环境。用能够 `import virtuoso_bridge` 的解释器运行。

## 查询本 skill 的函数与用法

在执行前不确定某个命令或 harness 函数做什么时，先问 skill 自己：

```sh
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py"              # 总览
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" --list       # 按类别列出公开名称
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" vsdevTest    # 签名、功能、示例、文档
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" check --json # 机器可读摘要
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" --search timeout
```

`skill_help.py` 完全离线，搜索 `SKILL.md`、`README.md` 和 `references/*.md`；
已知名称还会返回签名、简短功能、示例、注意事项和应阅读的文档。对于
**Cadence SKILL API** 的名称和语法（例如 `schCheck` 或
`dbOpenCellViewByType`），本 skill 的公开包**不携带 API Finder 数据**，需要
先在本机安装 Finder 快照。两种来源任选其一：

**方式 A：自行上传 Finder 文件**（目录或已有 `.enc` 快照）：

```sh
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" install \
  --from-dir /path/to/uploaded/doc/finder/SKILL
```

**方式 B：从 Docker 或虚拟机寻找**：

```sh
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" discover
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" install --from-docker
```

如果 `discover` 列出多个候选，按输出用
`install --from-docker <container> --container-path <path>` 指定。安装结果在
本机 skill 的 `api-finder/` 中（`.gitignore` 已忽略）；`install` 会生成
`manifest.json`，其 `source` 记录来源。

安装后查询：

```sh
"$PYTHON" "$SKILL_DIR/scripts/api_lookup.py" schCheck
```

`api_lookup.py` 在内存中解密本地快照，不会写出明文。默认密钥在公开的
`scripts/api_finder_store.py` 中，所以加密只用于防止直接浏览/搜索，**不是
访问控制**。尚未安装、目标版本不同或查不到时，回退到目标 CIW 的 SKILL API
Finder 或已安装文档。查看/重新加密/导出本地快照：

```sh
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" info
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" encrypt /path/to/doc/finder/SKILL --force
"$PYTHON" "$SKILL_DIR/scripts/api_finder_store.py" decrypt /tmp/vsd-api-finder-export
```

`decrypt` 导出的明文只用于本地维护，不要提交。

## 快速开始

自带示例不需要 PDK 数据，也不会修改任何 library：

```sh
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  check "$SKILL_DIR/examples/clamp/clamp.il" \
        "$SKILL_DIR/examples/clamp/clamp_tests.il"

# 使用能导入 virtuoso_bridge 的 Python：
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  test "$SKILL_DIR/examples/clamp/clamp.il" \
       "$SKILL_DIR/examples/clamp/clamp_tests.il" --json
```

预期的 live 结果：`status: "passed"`，六个测试，退出码 `0`。`check` 通过只是
静态结果；live 运行才是证明 SKILL 已在 Virtuoso 中执行的依据。

典型的人类可读输出：

```text
Virtuoso SKILL Forge 0.3.1  run 5822e8f3d918
  source: examples/clamp/clamp.il
  tests : examples/clamp/clamp_tests.il
  PASS  clamp keeps an in-range value
  PASS  clamp raises a low value
  ...
  Result: PASS (6 passed, 0 failed, 6 total)
```

为你自己的代码使用测试模板中的 `myTeam*` / `myPrefix*` 前缀，并把源码和测试
分开：

```skill
;; source.il
procedure(myTeamAdd(a b) a + b)

;; source_tests.il
vsdevTest("add two integers"
  lambda(() vsdevEqual(myTeamAdd(2 3) 5)))

vsdevTest("rejects nil"
  lambda(() vsdevError(lambda(() myTeamAdd(nil 1)))))
```

```sh
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" check source.il source_tests.il
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" test  source.il source_tests.il
```

`vsdevTest` 注册一个零参数 thunk。正常返回（包括 `nil`）算通过；要让测试失败，
使用 `vsdevEqual`、`vsdevTrue`、`vsdevFail` 或 `error(...)`。`vsdevRun()` 用
`errset` 捕获每个测试的普通 SKILL 错误，并为每个测试返回结构化记录。它无法
中断死循环、sleep、`exit()` 或弹窗——见下方安全说明。

## runner 验证了什么

每次 `test` 调用，runner 会：

1. **不接触 bridge**，检查分隔符、未闭合的字符串/注释、重复顶层 `procedure`
   定义和危险调用；
2. 通过 bridge 把 runtime、源码和测试上传到唯一的 ASCII
   `/tmp/vsd_<id>_*.il` 路径；
3. 加载 runtime，调用 `vsdevReset()`，加载源码，加载测试；
4. 调用 `vsdevRun()`，把返回的 SKILL 列表转成报告；
5. 删除自己的远端文件，除非设置了 `--keep-remote` 或结果不确定。

load wrapper 会报告 `CDS.log` 中的真实 `*Error*` 消息以及 `load` 的行号。
live 的 load/reset/run 调用使用 `retry_connect=False`，因此丢失的回包不会
被悄悄重放。超时会被报告为**不确定结果**：不清理、不重试。先检查 CIW 并核对
请求。

`--timeout` 限制每次 bridge 请求，而不是每个测试。一个文件里的所有测试都在
同一个请求中运行。这是为了简单、快速而有意如此设计，但一个慢测试也可能耗尽
整个预算。

## 安全模型

- **不是沙箱。** SKILL 会以所选 live CIW 的 license 和文件系统权限执行。加载
  前先读代码，尤其是第三方或模型生成的片段。
- **共享 CIW 归用户所有。** 探索性或修改测试优先使用 scratch/专用 CIW。除非
  这类 live 副作用已明确授权，否则不要让测试替换已有设计、运行仿真、保存
  设计或关闭对话框。
- **无人值守测试里不要用 GUI form 或长时间 sleep。** 它们会阻塞唯一的 CIW
  请求通道，使后续调用超时。
- **不要大范围清理。** 测试只拥有自己创建的对象。使用唯一名称与
  `unwindProtect` 清理表达式；本 harness 不提供回滚事务。runner 只移除自己
  随机命名的 `/tmp/vsd_*` 文件。
- **单一全局函数命名空间。** 加载文件可能重定义已加载的函数。使用独特前缀，
  避免使用 harness 的 `vsdev*` 名。scratch CIW 仍是最强隔离。
- **示例中不要含 secrets 或 foundry 数据。** 不要在公开仓库和日志中保留
  token、`.env` 值、PDK 数据或私有 cell 名。

## 结果与退出码

| 退出码 | 含义 |
|---|---|
| `0` | 静态检查干净，或所有注册测试通过 |
| `1` | 至少一个测试失败，或 `check` 发现错误 / 严格模式下的警告 |
| `2` | 设置、上传、静态检查、加载、连接、解析或协议错误——没有测试结论 |

`--json` 在 stdout 打印一个机器可读对象。通过的 live 报告包含
`summary: {total, passed, failed}`、每个测试的 `results`、`run_id`、使用的
远端路径，以及 `cleanup` 字段。完整协议和失败分类见
[runner-reference.md](references/runner-reference.md)。

runner 是**测试 harness**，不是电气验收工具。它不替代 Spectre 仿真、
schematic/layout 连接检查，也不替代 `virtuoso` skill 的 device/CDF 回调。
绿色测试只证明在该安装上执行过的断言。

## 扩展与贡献

- 源码和测试保持分开；测试应断言行为，而不只是“没有报错”。
- 新增静态检查行为时，在仓库根目录的 `tests/test_skill_dev.py` 增加测试；这些
  测试是离线的，不需要 Cadence license。
- 如果修改 harness 或 runner 协议，同步更新 `SKILL.md`、
  `references/runner-reference.md` 和 live verification 记录。
- 在宣称支持新的 Cadence 版本前，运行两个示例，并在
  [live-verification.md](references/live-verification.md) 新增按日期命名的章节，
  记录 Virtuoso 版本、命令和结果。
- 不要提交 token、`.env` 文件、实验路径、foundry PDK 数据或抓取的私有设计
  内容。使用合成或标准 `analogLib` 示例。

## 致谢

本 skill 建立在开源项目
[virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
之上：它提供了 bridge、CLI、Python/SKILL 执行层、skills、示例和文档，使 agent
可以操作 Virtuoso。非常感谢该项目的维护者与贡献者，特别是 Zhishuai Zhang、
Xintian Li、Nan Sun、Lu Jie，感谢他们以 MIT License 发布这个项目。

本技能是一个独立的 companion skill，并非 virtuoso-bridge-lite 的官方产品。
本包中的任何 bug 或限制由本包负责，而不是他们的责任。

## 许可证

MIT，与 virtuoso-bridge-lite 相同。详见 [LICENSE](LICENSE)。
