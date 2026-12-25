# Project Slim

**从必要性出发，保留原项目，在独立目录生成精简版，逐项验证功能。**

[English](README.md) · 简体中文 · [MIT 许可证](LICENSE)

一个项目经过几十轮 AI 编程，往往会留下多套实现、已经过时的开发说明和一次性脚本。新开一段对话，编程助手还是可能搜到这些旧文件。Project Slim 是一个 Codex 技能，它从一个问题开始。

> 假如今天只有一个空目录，要让这个项目照常运行、测试、构建，并能继续开发，必须放回哪些东西？

Codex 根据当前功能和维护要求追踪代码、资源与依赖。配套的 Python 脚本按保留清单创建副本。随后，Codex 在独立环境中对照基线验证行为，并说明哪些功能尚未覆盖。

```text
quote/               原项目，只读保留
quote-slim/          独立的精简版，可用于下一轮开发
```

基线、清单、测试产物和过程记录都放在另外的私有工作区。即使验证失败，你仍然可以继续使用原项目。

## 快速开始

需要 Codex、Python 3.9 或更高版本，以及目标项目本来就需要的构建和测试工具。配套脚本只用 Python 标准库。没有使用 Git 的项目也能精简。

**从 GitHub 安装**。将下面这行发给 Codex 即可。

```text
$skill-installer install https://github.com/CrazyNier/project-slim/tree/main/skills/project-slim
```

**手动安装**。下载或克隆本仓库，在仓库根目录用 Python 3 运行以下命令。

```sh
python -I -B -c "from pathlib import Path; import shutil; shutil.copytree('skills/project-slim', Path.home()/'.agents'/'skills'/'project-slim')"
```

命令只将 [技能目录](skills/project-slim/) 复制到 [Codex 的用户级技能目录](https://learn.chatgpt.com/docs/build-skills)。目标已存在时会停止。如果你已经在其他技能目录安装过旧版，请更新原有副本，避免重复安装。然后在要精简的项目中打开新的 Codex 对话。

**先看保留方案**

```text
$project-slim 只读审查当前项目，列出建议保留、建议排除和需要进一步验证的内容，不写文件。
```

**直接生成并验证精简版**

```text
$project-slim 生成独立精简版，保留命令行和对外 API 的现有行为。
对照运行原有测试和主要用户流程，列出没能验证的功能。
```

如果想先审核方案，可以加一句「列出保留清单后暂停，等我确认」。你也可以指定必须保留的入口、交付格式或兼容范围。

## 一个可以复现的例子

一个报价程序在运行时读取单价表。单价表被 Git 忽略，也没有出现在代码的导入语句中。少了它，正常报价就会失败。

| 文件 | 处理方式 | 判断依据 |
| --- | --- | --- |
| `quote.py`、`rates.json` | 保留 | 命令行程序必须读取单价表才能报价 |
| `README.md`、`.gitignore` | 保留 | 后续开发仍然需要使用说明和版本管理约定 |
| `quote_v1.py` | 只放进基线 | 已停用的原型，当前入口不再调用 |
| `debug.log` | 两边都不复制 | 上一次运行留下的临时输出 |
| `.env` | 清点时跳过 | 验证使用模拟配置 |

在[配套测试](tests/test_slim.py)中，普通文件从 **6 个减至 4 个**。跳过的 `.env` 不计入两边的数量。测试分别验证正常报价、最小合法数量和错误输入。另一项测试故意漏掉 `rates.json`，结果两种合法输入都失败了，错误输入仍能正常处理。只检查错误路径就会漏掉这次回归。

在仓库根目录运行以下命令，即可复现这个例子并执行其他检查。

```sh
python -I -B -m unittest discover -s tests -v
```

## 如何验证精简结果

1. **从需求倒推保留范围。** 从用户实际操作、程序入口、下游接口、构建过程和维护需求出发，检查动态加载、外部调用和数据文件。证据不足的内容先保留，列入待验证项。
2. **按当前磁盘状态清点。** 纳入本地改动，以及符合条件的未跟踪文件和被忽略文件。每条清单记录都要有明确的处理理由。脚本拒绝覆盖已有路径，也拒绝把副本建在原项目内。
3. **先记录原有行为。** 在独立基线中保留计划排除的旧实现，运行检查，记录实际输出、副作用和原有失败。按能单独验证的原因分批精简。
4. **逐项对照功能。** 用相同的输入和断言测试候选版的独立复本。逐项比较用例标识、跳过状态、退出码和实际结果。即使用例总数相同，也要检查测试文件和样例数据是否被改写。
5. **交付干净副本。** 重新核对原项目清单，按已验证的候选文件及其哈希生成交付目录。测试缓存留在工作区。报告分别列出新增回归、原有失败和没能验证的行为。

## 使用边界

- [配套脚本](skills/project-slim/scripts/slim.py)负责清点、复制、校验和比对。Codex 负责判断必要性并运行适合项目的检查。验证结论只覆盖实际测试过的行为。
- 基线不含已证实可丢弃的产物和被跳过的路径，不能用作完整备份。Git 历史、链接、特殊文件和常见凭证文件名默认排除。名称过滤无法发现所有秘密，复制前仍需检查遗漏项、本地数据和配置模板。
- 独立目录无法隔离项目代码的全部副作用。运行构建前应检查绝对路径、凭证、外部服务和依赖来源，并预留容纳多份副本的磁盘空间。切换工作目录前请先查看验证报告。

[技能说明](skills/project-slim/SKILL.md)和[工作流程](skills/project-slim/references/workflow.md)包含规则优先级、脚本命令及报告格式。修改脚本后请运行上面的测试，报告回归时请提供能复现问题的最小模拟示例。

## 致谢

本项目参考了社区在[隐式引用核查](https://github.com/jerseycheese/agent-skills/blob/main/skills/dead-code-cleanup/SKILL.md)、[递进清理](https://github.com/nanzhi84/dead-code-cleanup)、[文档与依赖精简](https://github.com/RusticStack/skills)、[记录既有行为](https://github.com/SkillMedev/legacy-modernization/blob/main/skills/characterization-test-writer/SKILL.md)和[小范围重构](https://github.com/addyosmani/agent-skills/blob/main/skills/code-simplification/SKILL.md)方面的做法。

## 许可证

[MIT](LICENSE) © 2026 Project Slim contributors.
