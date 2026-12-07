# 机安星知识库共享技能（`jianxing-wiki-skill`）

本仓库存放**机安星共享知识库**的跨 Agent 技能说明、分角色接入指南与跨平台同步脚本。

- **本仓库（公开，仅管理员维护）**：所有员工和任意 Agent 可直接读取、克隆或安装，无需权限。
- **知识库正文仓库（私有）**：`git@github.com:a1024708231/jianxing-wiki.git`，需要向管理员申请本机 SSH Deploy key 后才能拉取或维护。

## 员工快速接入（任意 Agent 通用）

把下面对应你角色的一句话发给当前使用的 Agent（Claude Code、Codex、Cursor、Hermes、Antigravity 等均可）：

- **只读查阅人员（默认）**：
  > 请先拉取公开技能仓库 `https://github.com/a1024708231/jianxing-wiki-skill.git` 到 `~/jianxing-wiki-skill`（Windows 用 `%USERPROFILE%\jianxing-wiki-skill`），然后按里面的 `skills/jianxing-knowledge/接入说明.md` 中的 **「A. 只读查阅人员用」** 带我完成首次接入。
- **维护写入人员**：
  > 请先拉取公开技能仓库 `https://github.com/a1024708231/jianxing-wiki-skill.git` 到 `~/jianxing-wiki-skill`（Windows 用 `%USERPROFILE%\jianxing-wiki-skill`），然后按里面的 `skills/jianxing-knowledge/接入说明.md` 中的 **「B. 维护写入人员用」** 带我完成首次接入。

## 目录说明

- [skills/jianxing-knowledge/SKILL.md](skills/jianxing-knowledge/SKILL.md)：共享知识库操作规范与权限红线。
- [skills/jianxing-knowledge/接入说明.md](skills/jianxing-knowledge/接入说明.md)：分角色首次配置步骤、SSH 443 备选、跨平台定时同步说明。
- [scripts/sync-wiki.py](scripts/sync-wiki.py)：跨平台（macOS / Linux / Windows）同步主脚本，支持 `--pull-only` 只读拉取与维护同步。
- [scripts/pull-wiki.sh](scripts/pull-wiki.sh) / [scripts/sync-wiki.sh](scripts/sync-wiki.sh)：macOS / Linux 命令行快捷包装。
- [scripts/resolve-sync-conflicts.py](scripts/resolve-sync-conflicts.py)：安全冲突处理（仅白名单 Markdown 正文自动双留，其余冲突报错停下）。
- [scripts/test_sync_wiki.py](scripts/test_sync_wiki.py)：本地自动化回归测试（`python3 scripts/test_sync_wiki.py`）。

## 权限边界

- 普通员工**只使用**本技能仓，**不修改**本仓内的技能文件与同步脚本。
- 在私有知识库 `jianxing-wiki` 中，普通维护员工**只维护知识库内容**（`raw/`、`notes/`、`index.md`、`log.md`），**不得修改** `SCHEMA.md`、`.gitignore` 等仓库规范文件。
