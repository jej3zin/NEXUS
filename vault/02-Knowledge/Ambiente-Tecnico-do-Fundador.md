# Ambiente técnico do fundador

Registro histórico consolidado em 2026-12-01. Informações de ambiente podem ficar desatualizadas; verificar ao executar.

## Estação e ferramentas
- Desktop Linux EndeavourOS (base Arch), sessão Wayland relatada em diagnóstico.
- GPU Intel integrada Raptor Lake-P/UHD observada em lspci. NVIDIA GeForce RTX 2050 de 4 GB VRAM informada anteriormente; disponibilidade/driver/offload efetivos devem ser medidos, não presumidos.
- Git e worktrees para isolamento de branches; Python 3.12+, uv; Node.js/TypeScript/Vite; Rust/Cargo/Tauri 2; WebKitGTK, WebKitWebDriver, tauri-driver e xvfb-run para validação.
- Ferramentas Linux de isolamento: Bubblewrap, prlimit e systemd de usuário; existência e eficácia devem ser verificadas a cada ambiente.
- Ollama local, modelos historicamente observados qwen2.5:3b (Q4_K_M, cerca de 1,9 GB), nomic-embed-text e qwen3:4b. Não instalar, atualizar ou selecionar modelo remoto sem autorização apropriada.
- O perfil histórico de planejamento CPU/4 GiB RAM, VRAM zero e contexto 4096 era um perfil de roteamento, não descrição completa da RAM física do computador.
- Inferência e benchmarks devem registrar backend, SHA/digest, quantização, contexto, hardware, parâmetros, latência e RAM/VRAM observadas.

## Operação Foundation
- Repositório privado de trabalho: https://github.com/jej3zin/NEXUS. GitHub é ferramenta de colaboração temporária/opcional, não dependência operacional.
- Backend `apps/backend`, API loopback 127.0.0.1:8765; desktop `apps/desktop`.
- Ollama local: 127.0.0.1:11434. Não abrir serviços em interfaces externas por padrão.
- Banco Foundation: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`. O legado tem banco separado e porta 8000; não misturar os dados.
- Validação oficial: `bash scripts/validate-foundation.sh`; opção `--native` quando pré-requisitos estiverem presentes.
- Serviço de CI local e atualizações: trabalho relacionado à PR #63; instalações e testes históricos foram realizados, mas estado atual deve ser confirmado.
- Já houve /tmp cheio, problemas de renderização Wayland, timeouts de planejamento, 422/503, conexão recusada, limites de ferramentas e incompatibilidade de versão de skill. Diagnosticar antes de alterar; não assumir que a causa anterior é a causa atual.
