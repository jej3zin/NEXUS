# NEXUS

[Português (Brasil)](../../../README.md) · [English](../en/README.md) · [Español](../es/README.md) · [Français](../fr/README.md) · [Русский](../ru/README.md) · [日本語](../ja/README.md) · [简体中文](../zh-CN/README.md)

[NEXUS Wiki](wiki.md) · [贡献、安全与许可](participation.md)

**由人类控制、持续演进的本地个人智能。**

NEXUS（Neural Engine for eXecution, Understanding and System）是个人 AI 助手项目，在个人计算机上整合对话、记忆、知识、规划、工具和代理。它旨在无需强制依赖云端 AI 即可运行，以明确权限、记录和恢复能力将知识转化为可验证的行动，而非取代人类权威。

## NEXUS 的特点

- Local-first：默认本地处理，外部集成为可选。
- 人类控制：Guardian 管理授权、撤销和停止；技能不授予权限。
- 技术独立：模型与工具可替换是架构目标，并非承诺普遍兼容。
- 连续性：持久记忆、监督学习、执行记录与恢复。
- 可验证演进：质量标准、测试与独立评审。

## 能力与发展方向

- 对话和知识：本地 Ollama 聊天、持久记忆及监督学习。
- 组织和执行：代理、规划、任务、资源与受控集成；可用性随修订版本而异。
- 技能：版本化的声明式操作、独立评审与激活；不等同于任意代码执行。
- 开发：监督式开发和验证；独立性与韧性仍需证明。
- 扩展目标：写作、编辑、书籍、原创游戏、网站、图像、视频、音频、广告、VPN、P2P、授权共享和防御性安全。并非全部已交付或通过验收。

## 架构与 Linux

Foundation 是官方本地软件系列。React/TypeScript/Tauri（Rust）桌面端、Python/FastAPI 后端、SQLite 存储及本地 Ollama 聊天。旧版历史与备份已保留。开发要求：Python 3.12+、uv、Node.js 22、npm、Rust/Cargo、Linux 上的 Tauri 2 开发库及已安装本地模型的 Ollama。服务保持在回环接口上；硬件需求取决于模型。

Backend: `127.0.0.1:8765` · SQLite: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`.

从仓库根目录，在两个终端分别启动后端和桌面端：

```bash
cd apps/backend
uv sync --locked
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

```bash
cd apps/desktop
npm ci
npm run tauri -- dev
```

在根目录运行 `bash scripts/validate-foundation.sh` 以测试前后端并构建前端；`--native` 增加 Rust 聊天传输测试（包括 Guardian 中断）、原生构建与 Tauri 窗口冒烟测试。`scripts/install-autostart.sh --enable-standalone` 只为下一次会话启用独立后端，不启动服务；不要用于受管理的安装。Foundation 启动时不会迁移旧数据库。

## 文档与参与

- [葡萄牙语 README 正本](../../../README.md)
- [Wiki（葡萄牙语）](../../wiki/README.md)
- [能力目录（葡萄牙语）](../../wiki/capabilities.md)
- [安装与恢复](../../guides/mvp-installation-recovery.md)
- [路线图](../../roadmaps/README.md)
- [章程 — 治理基础](../../../CONSTITUTION.md)
- [章程第2次修订 — 参考译文](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [贡献](../../../CONTRIBUTING.md)
- [安全](../../../SECURITY.md)
- [许可状态](../../../LICENSING.md)
- [代理操作指引](../../../AGENTS.md)

项目仍处于开发与逐步验收阶段。提案不代表功能已可用，候选修订不等于已安装版本。最终许可尚待决定。以葡萄牙语原文为准；链接文档可能使用葡萄牙语或英语。
