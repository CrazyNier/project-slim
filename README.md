# Project Slim

**Keep what the project needs. Leave the original untouched. Verify a smaller, independent copy.**

English · [简体中文](README.zh-CN.md) · [MIT](LICENSE)

Project Slim is a Codex skill for projects that have accumulated prototypes, stale instructions and duplicate implementations over many rounds of AI-assisted development. It starts with one question.

> What would we need in an empty directory to run, test, build and keep developing this project today?

Codex traces those requirements back to files and dependencies. A Python helper copies the selected files into a fresh directory. Codex then checks the result against a separate baseline and reports what it could verify.

```text
quote/               Original project, read-only
quote-slim/          Independent copy for the next round of development
```

Inventories, baselines, test runs and working notes stay in a separate private workspace. The original remains available even if a check fails.

## Get started

You need Codex, Python 3.9+ for the bundled helper and the tools your project normally uses to build and test. The helper uses only the Python standard library. Git is optional for the project you want to slim.

**Install from GitHub** by pasting this into Codex.

```text
$skill-installer install https://github.com/CrazyNier/project-slim/tree/main/skills/project-slim
```

**For a manual install**, download or clone this repository. From its root, run the following command using your Python 3 interpreter.

```sh
python -I -B -c "from pathlib import Path; import shutil; shutil.copytree('skills/project-slim', Path.home()/'.agents'/'skills'/'project-slim')"
```

This copies just [the skill](skills/project-slim/) to the [Codex user skills directory](https://learn.chatgpt.com/docs/build-skills). It stops if the destination already exists. If you have an older copy in another skill directory, update that copy to avoid duplicate entries. Start a new Codex session in the project you want to slim.

**Preview the decisions**

```text
$project-slim Audit this project. Show what you would keep, exclude or investigate. Do not write files.
```

**Build and verify a copy**

```text
$project-slim Create a standalone slim copy. Preserve the CLI and public API.
Compare the original test suite and the main user flows. List anything you could not verify.
```

For a review checkpoint, add “Stop after the retention plan and wait for my approval.” The bundled instructions are in Chinese. You can give the task and request the report in English.

## A small example you can reproduce

A quote calculator loads its price table at runtime. The author ignored the table in Git. Removing it breaks valid quotes even though the file has no source-code imports.

| Files | Decision | Reason |
| --- | --- | --- |
| `quote.py`, `rates.json` | Keep | The CLI needs both to calculate a price. |
| `README.md`, `.gitignore` | Keep | Preserve usage instructions and development conventions. |
| `quote_v1.py` | Baseline only | An older prototype has no current caller. |
| `debug.log` | Omit from both copies | A previous run produced it. |
| `.env` | Skip before classification | Use synthetic configuration for testing. |

The [test fixture](tests/test_slim.py) goes from **6 inventoried files to 4**. The skipped `.env` is outside both counts. Three cases cover a normal quote, the smallest valid quantity and an invalid input. A second test deliberately leaves out `rates.json`. Both valid quotes fail, while the error case still passes.

Run the fixture and the rest of the checks from the repository root.

```sh
python -I -B -m unittest discover -s tests -v
```

## How verification works

1. **Map what must keep working.** Start from user flows, entry points, public contracts, build steps and maintenance needs. Review dynamic loading, external consumers and data files. Keep uncertain items pending investigation.
2. **Work from the files on disk.** The inventory includes local edits and eligible untracked or ignored files. Every inventoried path needs a reasoned decision. The helper refuses an existing output or a destination inside the source.
3. **Establish a baseline.** Run checks in an independent copy that still contains the proposed removals. Capture actual outputs, side effects and existing failures. Review changes in small groups.
4. **Compare like with like.** Test a replica of the reviewed candidate with the same inputs and assertions. Check case IDs, skipped tests, exit codes and observed results. Review changed tests and fixtures even when counts match.
5. **Deliver a clean copy.** Recheck the source inventory and reproduce the reviewed candidate from its file hashes. Build caches from the test run stay behind. The report distinguishes regressions, pre-existing failures and untested behavior.

## Boundaries

- The [helper](skills/project-slim/scripts/slim.py) inventories, copies and compares. Codex selects the rules and runs suitable checks. Passing comparisons cover only the behavior actually exercised.
- The baseline excludes verified disposable files and skipped paths. It is not a full backup. Git history, links, special files and common credential filenames are excluded. Review omissions, local data and configuration templates before copying. Filename filters cannot detect every secret.
- Separate folders do not sandbox project code. Check absolute paths, credentials, external services and dependencies before running a build. Allow space for several copies. Review the report before switching projects.

See the [skill instructions](skills/project-slim/SKILL.md) and [workflow reference](skills/project-slim/references/workflow.md) for rule precedence, commands and report formats. For changes to the helper, run the test suite above and include a minimal synthetic example of any regression.

## Acknowledgments

These community skills informed the checks for [hidden references](https://github.com/jerseycheese/agent-skills/blob/main/skills/dead-code-cleanup/SKILL.md), [newly unused dependencies](https://github.com/nanzhi84/dead-code-cleanup), [documentation and dependency cleanup](https://github.com/RusticStack/skills), [behavior capture](https://github.com/SkillMedev/legacy-modernization/blob/main/skills/characterization-test-writer/SKILL.md) and [focused refactoring](https://github.com/addyosmani/agent-skills/blob/main/skills/code-simplification/SKILL.md).

## License

[MIT](LICENSE) © 2026 Project Slim contributors.
