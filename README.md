# Virtuoso SKILL Forge — Cadence Virtuoso SKILL 开发与验证技能

一个轻量、宿无关的 Agent Skill，用于通过
[virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
**编写、离线静态检查并在真实 Cadence Virtuoso 中运行单元测试验证 SKILL（`.il`）代码**。

仓库：<https://github.com/xiblack/virtuoso-skill-dev>（MIT）。

```text
查目标安装的文档 (virtuoso-bridge skill-find/skill-info) → 编写源码与测试
→ 离线静态检查 (check) → 载入 live CIW 执行单测 (test) → 按结构化 PASS/FAIL 证据迭代
```

本技能以 [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
的 **SKILL API 接口函数作为核心基础库**（直接复用 `VirtuosoClient`、`skill_output.parse_sexpr`、`virtuoso.ops`、`basic.composition` 及 `schematic`/`layout`/`symbol`/`maestro` 等 SKILL 构造与执行接口），聚焦于**自定义 `.il` 代码的离线门禁与 Virtuoso 内单测闭环**；不重复造轮子，连接管理、共享 CIW 守卫与 Cadence 文档检索（`doc-info` / `skill-find` / `skill-info` / `doc-search`）均直接复用上游库。

## 功能一览

| 功能 | 入口 | 说明 |
|---|---|---|
| 离线静态检查 | `scripts/skilldev.py check FILE...` | 不连 Virtuoso，检查括号/字符串/块注释闭合、重复顶层 `procedure`/`defun` 定义，并告警 `exit`、GUI 弹窗、删除、shell、仿真等危险调用。 |
| 真实 Virtuoso 单元测试 | `scripts/skilldev.py test SOURCE TESTS [--load DEP] [--profile P] [--guard]` | 直接复用 `virtuoso-bridge-lite` 客户端与 SKILL API 上传 runtime、可选依赖、源码与测试至随机 ASCII `/tmp/vsd_<id>_*.il`，按序加载并逐条执行 `vsdevTest`，返回结构化 PASS/FAIL 报告。 |
| JSON 报告与退出码 | `--json` | 输出 `status`、`run_id`、`summary`、`results`、`error`、`uncertain`、`cleanup`；退出码 `0/1/2` 区分通过、失败与无结论错误。 |
| Virtuoso 内测试 Harness | `scripts/skilldev_runtime.il` | 提供 `vsdevReset`、`vsdevTest`、`vsdevRun`、`vsdevEqual`、`vsdevNear`、`vsdevTrue`、`vsdevFail`、`vsdevError`、`vsdevErrorMatch`。 |
| SKILL 实战参考 | `references/` | IC 6.1.7 实测踩坑笔记（`language-notes.md`）、测试写法模板（`testing-patterns.md`）、可调用库封装规范（`api-packaging.md`）、Runner 协议与实测记录。 |
| 任意 Agent 安装 | `scripts/install-for-agent.sh <skills-dir>` | 按开放 Agent Skills 规范复制到任意宿主的 skills 目录，拒绝覆盖已有安装。 |
| 示例与离线测试 | `examples/`、`tests/` | 自带纯 SKILL `clamp`（6 个 live 测试）与只读 `analogLib` `db-read`（2 个 live 测试）示例，以及离线 `pytest` 套件。 |

## 环境要求

- 已配置可连通的 [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)（仅 live `test` 需要；离线 `check` 无需 Virtuoso）。
- Python 3.9+，且运行解释器中可 `import virtuoso_bridge`（如项目 `.venv/bin/python`）。
- 无额外第三方依赖，不需要 MCP server 或 Node。

内置 live 流程已在 **Virtuoso 6.1.7-64b** 上实测验证（见
[references/live-verification.md](references/live-verification.md)）。

## 安装

遵循开放的 Agent Skills 目录约定（根目录含 `SKILL.md`），可直接 clone 或使用安装脚本：

```sh
# 方式 1：直接 clone 到宿主的 skills 目录（示例：Claude Code / DeepSeek Harness 等）
git clone https://github.com/xiblack/virtuoso-skill-dev.git \
  "<skills-dir>/virtuoso-skill-dev"

# 方式 2：在仓库内运行通用安装脚本（不会覆盖已有目录）
sh scripts/install-for-agent.sh "<skills-dir>"
```

安装后重新加载宿主 skill 列表，并设置变量：

```sh
export SKILL_DIR="/absolute/path/to/skills/virtuoso-skill-dev"
export PYTHON="/path/to/.venv/bin/python"   # 能 import virtuoso_bridge 的解释器
```

## 快速开始

### 1. 查 API 与确认连接（复用 `virtuoso-bridge`）

```sh
virtuoso-bridge status
virtuoso-bridge doc-info
virtuoso-bridge skill-find schCheck
virtuoso-bridge skill-info schCheck
```

### 2. 跑通自带示例（无 PDK 依赖、不修改任何设计）

```sh
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  check "$SKILL_DIR/examples/clamp/clamp.il" \
        "$SKILL_DIR/examples/clamp/clamp_tests.il"

"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  test  "$SKILL_DIR/examples/clamp/clamp.il" \
        "$SKILL_DIR/examples/clamp/clamp_tests.il" --json
```

### 3. 编写你自己的源码与测试

保持源码只定义函数、无顶层副作用；测试放在独立的 `*_tests.il`：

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

`vsdevTest` 接收零参数函数对象（`lambda(() ...)`），正常返回（包括 `nil`）即为通过；通过 `vsdevEqual`、`vsdevTrue`、`vsdevFail` 或 `error(...)` 触发失败。

## 退出码与安全边界

| 退出码 | 含义 |
|---|---|
| `0` | 离线检查干净，或所有注册测试全部通过 |
| `1` | 至少一个测试失败，或 `check` 发现错误 / `--strict-warnings` 触发警告 |
| `2` | 环境、上传、静态检查、加载、连接或协议错误（无测试结论） |

* **不是沙箱**：SKILL 以当前 CIW 的权限执行，加载前务必审阅代码；修改类测试请使用专用/scratch CIW 并通过 `unwindProtect` 清理自建对象。
* **单一全局命名空间**：新函数请使用唯一项目前缀，避免使用 `vsdev*` 或覆盖已有全局函数。
* **超时即不确定态**：live 加载与执行均使用 `retry_connect=False`；遇到超时或 `uncertain: true` 时不清理、不重试，请先检查 CIW 并核对原请求。
* **分层验证**：`check` 仅是词法级检查，`test` 仅验证已执行的断言，均不替代 Spectre 仿真或 DRC/LVS 签核。

## 包内文件

| 路径 | 用途 |
|---|---|
| [`SKILL.md`](SKILL.md) | Agent 入口：精简工作流、安全规则与参考索引 |
| [`scripts/skilldev.py`](scripts/skilldev.py) | 离线静态检查器与 live 测试 runner CLI |
| [`scripts/skilldev_runtime.il`](scripts/skilldev_runtime.il) | 在 Virtuoso 内运行的轻量经典 SKILL harness |
| [`scripts/install-for-agent.sh`](scripts/install-for-agent.sh) | 宿无关的 skill 目录复制安装脚本 |
| [`references/bridge-skill-api.md`](references/bridge-skill-api.md) | 复用 `virtuoso-bridge-lite` SKILL API 接口函数作为基础库的目录与组合模式 |
| [`references/language-notes.md`](references/language-notes.md) | IC 6.1.7 实测 SKILL 常见语义坑 |
| [`references/testing-patterns.md`](references/testing-patterns.md) | 测试编写模板、浮点断言、只读与清理模式 |
| [`references/api-packaging.md`](references/api-packaging.md) | 可复用 SKILL 函数库封装模板与交付检查表 |
| [`references/runner-reference.md`](references/runner-reference.md) | CLI 选项、JSON 协议、错误分类与清理行为 |
| [`references/live-verification.md`](references/live-verification.md) | Virtuoso 6.1.7-64b 实测验证记录 |
| [`examples/`](examples/) | `clamp`、只读 `db-read` 以及复用 `virtuoso-bridge-lite` 构造 SKILL 的 `bridge-compose` 示例 |
| [`tests/test_skill_dev.py`](tests/test_skill_dev.py) | 离线单元测试（无需 Cadence license） |

## 致谢与许可证

本技能构建在开源项目 [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite) 之上，感谢项目维护者与贡献者（Zhishuai Zhang、Xintian Li、Nan Sun、Lu Jie）以 MIT 许可证开源该项目。本仓库为独立的 companion skill，采用 [MIT License](LICENSE)。
