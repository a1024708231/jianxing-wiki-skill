# 机安星知识库共享技能（`jianxing-wiki-skill`）

本仓库（公开，管理员维护）存放机安星共享知识库的通用技能、接入说明与跨平台同步脚本；知识库正文在私有仓库 `a1024708231/jianxing-wiki`（需管理员配 SSH Deploy key）。

## 快速接入（发给任意 Agent）

- **只读查阅（默认）**：
  > 帮我接入机安星知识库（只读）：拉取 `https://github.com/a1024708231/jianxing-wiki-skill.git`，按里面的接入说明带我完成配置。
- **维护写入**：
  > 帮我接入机安星知识库（维护）：拉取 `https://github.com/a1024708231/jianxing-wiki-skill.git`，按里面的接入说明带我完成配置。

## 目录

- [skills/jianxing-knowledge/SKILL.md](skills/jianxing-knowledge/SKILL.md)：共享知识库操作原则与边界。
- [skills/jianxing-knowledge/接入说明.md](skills/jianxing-knowledge/接入说明.md)：首次接入流程与定时同步说明。
- [scripts/sync-wiki.py](scripts/sync-wiki.py)：跨平台同步脚本（支持 `--pull-only` 只读拉取与维护同步；macOS/Linux 另有 `pull-wiki.sh` / `sync-wiki.sh`）。
- [scripts/resolve-sync-conflicts.py](scripts/resolve-sync-conflicts.py) / [scripts/test_sync_wiki.py](scripts/test_sync_wiki.py)：冲突处理与回归测试。
