# NEXUS Wiki

[Português (Brasil)](../../wiki/README.md) · [English](../en/wiki.md) · [Español](../es/wiki.md) · [Français](../fr/wiki.md) · [Русский](../ru/wiki.md) · [日本語](../ja/wiki.md) · [简体中文](../zh-CN/wiki.md)

NEXUS 是在人的控制下将知识与行动结合的本地个人 AI 项目，架构以技术独立、隐私、连续性和可验证演进为目标。

[本地化介绍](README.md) · [贡献、安全与许可](participation.md)

参考译文，以葡萄牙语原文为准。完整技术指南与规格仅提供链接，未在此翻译。

## 能力与技能

技能是具有输入、预期结果、授权范围和验证方式的有限能力。可以提出技能并不意味着可以激活或执行它。

### 已文档化的基础

| 领域 | 参考 |
| --- | --- |
| 本地模型聊天 | [Foundation](../../../README.md) |
| 代理与工具 | [Agents](../../architecture/agents-v0.5.md) |
| 监督学习 | [Learning](../../architecture/learning-v0.6.md) |
| 记忆 | [Memory](../../architecture/advanced-memory-v1.6.md) |
| 声明式技能 | [Skills v1.2](../../architecture/skills-evolution-v1.2.md) |
| 模型选择 | [Model Router](../../architecture/model-router-v1.7.md) |
| 组织与日程 | [Agenda](../../architecture/agenda-scheduler-v1.16.md) |
| 维护 | [Self-maintenance](../../architecture/self-maintenance-v1.0.1.md) |

引用描述特定修订版本，包括限制和尚未完成的工作。所述技能实现从固定操作、不可变版本、测试夹具、独立评审与激活开始，并非任意代码执行语言。每个修订的验收都需要独立证据。

### 扩展领域

| 类别 | 目标示例 |
| --- | --- |
| 写作与语言 | 书籍、写作、编辑、翻译、脚本、编辑研究 |
| 开发 | 编程、原创游戏、网站、应用、测试与文档 |
| 视听与营销 | 图像、插画、设计、视频、音频、广告、演示 |
| 知识与生产力 | 图书馆、研究、项目组织、日程、电子表格与分析 |
| 网络与隐私 | VPN、P2P、去中心化、授权共享与隐私 |
| 防御性安全 | 在获授权环境中的审计、诊断与漏洞分析 |
| 本地运行 | 监督自动化、备份、维护与监控 |

以上是扩展目标，不是全部交付的功能。采用取决于优先级、授权、硬件、使用权、集成和验收。NEXUS 独立性仍是运行优先事项。技能不得授予权限、绕过 Guardian、隐瞒故障或超出授权范围。

## 架构

Foundation 将原生界面与本地服务结合，旨在保持运行核心不依赖单一供应商，并允许受控集成。

| 层 | 职责 |
| --- | --- |
| React/Tauri 桌面端 | 交互、状态展示和用户控制 |
| FastAPI 后端 | 经身份验证的本地 API、规则、持久化和编排 |
| SQLite | 持久数据和本地记录 |
| Ollama | 本地聊天推理；模型和要求各异 |
| Guardian | 授权、撤销和中断 |
| 代理、记忆与技能 | 受监督的能力与限定范围 |
| Mission | 协调持久目标的提案，不重复现有引擎 |

概念流程：用户 → 桌面端 → 后端 → 授权与能力选择 → 有限执行 → 结果与证据。这是架构视图，并非覆盖全部机制的证明。默认离线不代表每项外部集成均可在无互联网时使用。

[Ecossistema](../../ECOSYSTEM.md) · [Guardian](../../architecture/guardian-v0.4.md) · [Mission](../../architecture/nexus-mission.md) · [NCP-001](../../roadmaps/NCP-001.md)

## 入门

Foundation 面向本地 Linux。开发需要 Python 3.12+、uv、Node.js 22、npm、Rust/Cargo、Tauri 2 开发库。聊天使用安装本地模型的 Ollama。硬件和内存取决于模型与使用场景；不公布未经验证的最低要求。

按照链接中的命令和安装恢复指南进行备份、回滚。受管理的安装有专门流程。API 保持在回环接口。

[本地化介绍](README.md) · [Backend](../../../apps/backend/README.md) · [Desktop](../../../apps/desktop/README.md) · [安装与恢复](../../guides/mvp-installation-recovery.md)

检查模型、权限、资源及修订版本；撤销不再需要的授权。不分享令牌或私有数据库。更新活动安装前在隔离环境验证。如出现故障，保留日志和 SHA。PR 或 CI 通过不等于 Launcher 实机验收。

## 治理

所有者权威、人工控制、可验证真实性和安全性引导 NEXUS 演进。独立性是运行和技术独立，绝不是脱离所有者意愿。2026年12月1日批准的章程仍有效；R2 为创始人审议草案，无自动规范效力。规范变更须明确决定。文档不委派权限，也不授权发布、合并或部署。

- [章程基础参考](../../../CONSTITUTION.md)
- [现行章程](../../../vault/04-Decisions/Constituicao-NEXUS.md)
- [R2 草案译文](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [NCP-001](../../roadmaps/NCP-001.md)
- [贡献、安全与许可](participation.md)

## 葡萄牙语原文

[Wiki](../../wiki/README.md) · [能力与技能](../../wiki/capabilities.md) · [架构](../../wiki/architecture.md) · [入门](../../wiki/getting-started.md) · [治理](../../wiki/governance.md)

## 技术参考（葡萄牙语）

- [代理角色](../../agents/README.md)
- [36 类技能的编辑目录](../../skills/README.md)
- [技术架构索引](../../architecture/README.md)

这些类别不是可执行技能，文档不授予权限。

- [技术导航与能力分类](technical-overview.md)
