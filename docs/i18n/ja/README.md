# NEXUS

[Português (Brasil)](../../../README.md) · [English](../en/README.md) · [Español](../es/README.md) · [Français](../fr/README.md) · [Русский](../ru/README.md) · [日本語](../ja/README.md) · [简体中文](../zh-CN/README.md)

[NEXUS Wiki](wiki.md) · [貢献・安全・ライセンス](participation.md)

**人間の管理下で進化するローカルな個人向け知能。**

NEXUS（Neural Engine for eXecution, Understanding and System）は、対話、記憶、知識、計画、ツール、エージェントを個人のコンピューターに統合する AI アシスタントプロジェクトです。クラウド AI への必須依存なしで動作し、明示的な権限、記録、復旧によって知識を検証可能な行動へ変えることを目指します。人間の権限に取って代わるものではありません。

## NEXUS の特徴

- Local-first：既定でローカル処理を行い、外部連携は任意。
- 人間による制御：Guardian が権限、取消し、停止を管理。スキルは権限を付与しない。
- 技術的独立性：モデルやツールの置換を目指すが、普遍的な互換性を保証しない。
- 継続性：永続的な記憶、監督下の学習、実行記録と復旧。
- 検証可能な進化：品質基準、テスト、独立した審査。

## 能力と方向性

- 対話と知識：ローカル Ollama チャット、永続的な記憶、監督下の学習。
- 整理と実行：エージェント、計画、タスク、資源、制御された連携。利用可否は改訂ごとに異なる。
- スキル：版管理された宣言的操作、審査と起動の分離。任意コードの実行ではない。
- 開発：監督下の開発と検証。独立性と耐障害性はなお実証が必要。
- 拡張目標：執筆、編集、書籍、オリジナルゲーム、サイト、画像、動画、音声、広告、VPN、P2P、許可された共有、防御的セキュリティ。すべてが提供・受入検証済みではない。

## アーキテクチャと Linux

Foundation は正式なローカル向け系列です。React/TypeScript/Tauri（Rust）デスクトップ、Python/FastAPI バックエンド、SQLite、ローカル Ollama チャットで構成されます。旧システムの履歴とバックアップは保持されています。必要環境：Python 3.12+、uv、Node.js 22、npm、Rust/Cargo、Linux の Tauri 2 ライブラリ、ローカルモデルを導入した Ollama。サービスはループバックに限定し、ハードウェア要件はモデルに依存します。

Backend: `127.0.0.1:8765` · SQLite: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`.

リポジトリのルートから、別々の端末でバックエンドとデスクトップを起動します。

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

ルートで `bash scripts/validate-foundation.sh` を実行するとバックエンドとフロントエンドをテストし、フロントエンドをビルドします。`--native` は Rust のチャット転送テスト（Guardian による停止を含む）、ネイティブビルド、Tauri ウィンドウのスモークテストを追加します。`scripts/install-autostart.sh --enable-standalone` はサービスを起動せず次回セッションの独立バックエンドのみを有効にします。管理されたインストールには使用しないでください。Foundation は起動時に旧データベースを移行しません。

## 文書と参加

- [正本 README（ポルトガル語）](../../../README.md)
- [Wiki（ポルトガル語）](../../wiki/README.md)
- [能力カタログ（ポルトガル語）](../../wiki/capabilities.md)
- [インストールと復旧](../../guides/mvp-installation-recovery.md)
- [ロードマップ](../../roadmaps/README.md)
- [憲章 — ガバナンスの基礎](../../../CONSTITUTION.md)
- [憲章第2版 — 参考翻訳](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [貢献](../../../CONTRIBUTING.md)
- [セキュリティ](../../../SECURITY.md)
- [ライセンスの状況](../../../LICENSING.md)
- [エージェント向け指示](../../../AGENTS.md)

開発および段階的な受入検証中です。提案は利用可能な機能ではなく、候補版はインストール済みリリースではありません。最終ライセンスは未決定です。ポルトガル語原文が優先し、参照先はポルトガル語または英語の場合があります。
