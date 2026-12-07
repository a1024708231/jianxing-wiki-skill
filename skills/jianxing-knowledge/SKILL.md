---
name: jianxing-knowledge
description: Use when 机安星知识库 / jianxing-wiki（查阅、入库、接入、同步）. Shared Git wiki; read SCHEMA.md first.
---

# 机安星共享知识库

任意能读写文件、跑终端的 Agent 通用，不绑定单一产品。

## 两个仓库

- **技能仓（公开，只读使用）**：`https://github.com/a1024708231/jianxing-wiki-skill.git`（默认位于用户主目录 `jianxing-wiki-skill`）。管理员维护，员工只做拉取更新，不改仓内文件。
- **知识库（私有，SSH 鉴权）**：`a1024708231/jianxing-wiki`（默认位于用户主目录 `jianxing-wiki`，可用 `JIANXING_KNOWLEDGE_ROOT` 覆盖），分支 `main`。已有 `origin` 保持不变。

## 核心原则

1. **权限边界**：普通员工只维护知识内容（`raw/`、`notes/`、`index.md`、`log.md`），不改技能仓，也不改知识库内的 `SCHEMA.md` 和 `.gitignore`。
2. **默认只读**：纯查阅默认按只读处理（只拉取、不改文件、不提交）。只有明确要写入或修改时才走维护流程，改前先给默认方案、确认后再写；写完提交相关文件并 push，严禁 `force-push`。
3. **先读规范**：动手前先读知识库内的 `SCHEMA.md` 和 `index.md`。分类、命名、原文能否改字及业务口径红线，一律以 `SCHEMA.md` 为准。
4. **基本约定**：原文进 `raw/` 不改字，整理稿进 `notes/`；改完更新 `index.md`，`log.md` 只在末尾追加；密钥、`.env`、私人文件、闲聊和未授权大文件（>15 MiB）不入库。
5. **首次接入**：本机没有知识库时，按 [接入说明](接入说明.md) 引导完成 SSH 钥匙申请与克隆。

## 同步脚本（跨平台）

- **只读拉取**：`scripts/sync-wiki.py --pull-only`（macOS/Linux 可用 `scripts/pull-wiki.sh`）。只快进拉取，不提交不推送。
- **维护同步**：`scripts/sync-wiki.py`（macOS/Linux 可用 `scripts/sync-wiki.sh`）。提交前自动校验身份、受保护文件、冲突标记与文件体积；仅对 `log.md`、`index.md` 与 `notes/` 正文自动双留冲突，其余冲突直接停下交人工处理。
- 装技能或克隆**不会**自动定时同步；需要每日同步时，按当前系统或 Agent 自带调度挂对应命令即可。
