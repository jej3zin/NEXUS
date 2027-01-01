# NEXUS Foundation — desktop

Aplicativo desktop React/Tauri que fornece a interface do NEXUS Foundation.

## Executar no Linux

Inicie o [backend Foundation](../backend/README.md) em `127.0.0.1:8765`. Com Node.js 22, npm, Rust/Cargo e os pré-requisitos Linux do Tauri instalados, execute neste diretório:

```sh
npm ci
npm run tauri -- dev
```

Para validação local e smoke test nativo, consulte o [README principal](../../README.md).

## Perfis locais

No Linux, inicie o desktop compilado e seu backend em perfil local separado com `python3 scripts/start-profile.py trabalho`, a partir da raiz do repositório. Consulte [perfis Foundation](../../docs/architecture/profiles-personalization-v1.19.md) para armazenamento, modos de sessão e retenção em sessão privada.
