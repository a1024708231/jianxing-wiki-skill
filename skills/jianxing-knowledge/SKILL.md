---
name: jianxing-knowledge
description: Use when reading, onboarding, syncing, or updating the shared jianxing-wiki Git knowledge base. Always read the wiki's SCHEMA.md first.
---

# 机安星共享知识库技能

任意能跑终端、读写文件的 Agent 都可以用，不绑定单一 Agent 产品。

## 两个仓库的职责与边界（必读）

- **本技能仓（公开，只读使用）**：`https://github.com/a1024708231/jianxing-wiki-skill.git`，本机默认目录 `~/jianxing-wiki-skill`（Windows 为 `%USERPROFILE%\jianxing-wiki-skill`）。存放本技能与跨平台同步脚本，**由管理员统一维护**。
- **私有知识库仓（需 SSH Deploy key 授权）**：`a1024708231/jianxing-wiki`（分支 `main`，只走 SSH；员工机按 [接入说明](接入说明.md) 走别名 `git@github.com-jianxing:a1024708231/jianxing-wiki.git`，不要擅自修改已有 `origin`）。本机默认目录 `~/jianxing-wiki`（Windows 为 `%USERPROFILE%\jianxing-wiki`），可用环境变量 `JIANXING_KNOWLEDGE_ROOT` 覆盖。

### 严格权限红线（普通员工与 Agent 必须遵守）

1. **禁止改动技能仓**：普通员工和 Agent **不得修改** `jianxing-wiki-skill` 内的任何技能文件、接入文档或同步脚本；需要更新技能时只做 `git pull --ff-only`。
2. **只维护知识库内容**：在私有库 `jianxing-wiki` 中，普通维护员工**只允许维护知识库内容**（`raw/`、`notes/`、`index.md`、`log.md`，以及经管理员明确指定的资产目录），**禁止修改 `SCHEMA.md`、`.gitignore`**，也不得在知识库内新建或修改 `skills/`、`scripts/` 目录。
3. **不入库敏感与无关内容**：密钥、`.env`、私钥、个人临时文件、闲聊、超过 15 MiB 的未授权大文件严禁入库。

## 何时用

- 查阅、入库、修改机安星共享知识库。
- 本机还没有私有库、需要生成 SSH 钥匙申请权限并 clone。
- 配置只读拉取或维护端定时同步。

## 区分只读端与维护端

动手前先确认本机角色：

- **只读端**（无 push 权限 / 仅查阅）：
  - 更新只运行只读拉取：
    - macOS / Linux：`~/jianxing-wiki-skill/scripts/pull-wiki.sh`
    - Windows：`py -3 "%USERPROFILE%\jianxing-wiki-skill\scripts\sync-wiki.py" --pull-only`
    - 或在知识库目录执行 `git pull --ff-only`
  - **禁止修改仓内文件、禁止 `git commit`、禁止运行会提交推送的 `sync-wiki.sh` 或无参 `sync-wiki.py`**。
- **维护端**（有 push 权限）：
  1. 动手前先同步：`git pull --rebase`（或跑 `~/jianxing-wiki-skill/scripts/sync-wiki.sh` / `python3 ~/jianxing-wiki-skill/scripts/sync-wiki.py`）。没有库则按 [接入说明](接入说明.md) 生成 SSH 钥匙、配置 Git 身份后 clone。
  2. **先读私有库内的 `SCHEMA.md` 和 `index.md`**，再改文件。具体分类、目录结构、原文能否改字、业务口径防混用红线与命名规范，全部以私有库内的 `SCHEMA.md` 为准。
  3. 确认后再写：先给用户推荐默认，确认后再落盘。写完只提交本次相关知识库文件并 `git push`，回报路径与 `git status`。
  4. 严禁 `force-push`；不要自己往远端加 Deploy key 或协作者。

## 通用写库约定

- **分层**：原文进 `raw/<分类>/`，用字、标点、换行不改；整理稿进 `notes/<分类>/`，文件名用小写连字符并带 YAML frontmatter（`title` / `date` / `category`）。
- **索引与日志**：改完更新 `index.md`；`log.md` 只在末尾追加，不要用截断或分页读到的旧片段重写整份 `log.md`。
- **本地临时文件**：聊天软件等临时导入路径不要当作持久来源，需先拷入 `raw/` 再整理。
- **历史绝对路径**：私有库内若存在他人历史机器的来源路径，仅作来源追溯，不要当作本机执行依赖。

## 同步与冲突脚本

- 维护同步：`~/jianxing-wiki-skill/scripts/sync-wiki.py`（macOS/Linux 也可调 `sync-wiki.sh`）。提交前自动校验 Git 身份、受保护规范文件（默认拒绝自动提交 `SCHEMA.md`、`.gitignore`、`skills/`、`scripts/`）、单文件大小（默认上限 15 MiB）与冲突标记；禁止 `force-push`。
- 只读拉取：`~/jianxing-wiki-skill/scripts/sync-wiki.py --pull-only`（macOS/Linux 也可调 `pull-wiki.sh`）。只拉取并快进，绝不提交或推送。
- 自动冲突边界：**仅允许** `log.md`、`index.md` 与 `notes/` 下的 Markdown 正文（不含开头 YAML frontmatter）自动双留；`raw/`、`assets/`（含 `.json`）、`SCHEMA.md` 及二进制文件冲突会直接报错停下（退出码 2），留给人工核对解决后再 `git rebase --continue`。
- 装技能或 clone **不会**自动同步。需要每日自动更新，请按 [接入说明](接入说明.md) 在本机自挂定时任务。
