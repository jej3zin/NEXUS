# Inventário de dependências e direitos — R9

**Data:** 01/01/2027. **Estado:** levantamento técnico preliminar para deliberação de licenciamento; nenhuma licença concedida. Base: `81afdd55ef0399beb5189445965bb8a074228a8d`.

## Método e integridade

Consulta integral, somente leitura, dos três manifestos e locks no SHA exato acima. Os seis blobs fornecidos coincidiram com a árvore Git não truncada. Extração dos blocos de pacote de uv/Cargo e das entradas `packages` do lock npm; separação das três raízes locais. Nenhuma instalação, acesso a registro de pacotes, build, análise binária ou teste de runtime. A lista completa consta no [registro R9](dependency-register-r9.md).

| Fonte | SHA de blob |
| --- | --- |
| [apps/backend/pyproject.toml](../../apps/backend/pyproject.toml) | `70686274a6b0d5132926caf17c4741ac7f363bee` |
| [apps/backend/uv.lock](../../apps/backend/uv.lock) | `b56e26c77035a5190888609398b33041b4467c58` |
| [apps/desktop/package.json](../../apps/desktop/package.json) | `5b19ae42329748db4b7549bdcb401b57c251dbb4` |
| [apps/desktop/package-lock.json](../../apps/desktop/package-lock.json) | `31fffd624860d919f93f00c660607bf4d65ba236` |
| [apps/desktop/src-tauri/Cargo.toml](../../apps/desktop/src-tauri/Cargo.toml) | `8a0c7a137768304a5f0c1c0d66a698f72aa65dbc` |
| [apps/desktop/src-tauri/Cargo.lock](../../apps/desktop/src-tauri/Cargo.lock) | `c3a489e64538275bd8652c3c6acb09fef76b53b4` |

## Resultado

| Ecossistema | Registros totais | Externos | Licença declarada no lock (externos) | Sem campo de licença (externos) |
| --- | ---: | ---: | ---: | ---: |
| Python / uv | 40 | 39 | 0 | 39 |
| JavaScript / npm | 114 | 113 | 113 | 0 |
| Rust / Cargo | 437 | 436 | 0 | 436 |
| **Total** | **591** | **588** | **113** | **475** |

O denominador é a quantidade de entradas externas de três locks, não o número de componentes embarcados na versão Linux. Há versões distintas de um mesmo nome, dependências de desenvolvimento, condicionais e de múltiplos alvos. Não foi calculado fechamento por artefato. Os 475 campos ausentes não significam que os pacotes sejam sem licença: uv e Cargo não registram tais declarações nesta árvore.

### Licenças declaradas em npm

| Expressão no lock | Entradas |
| --- | ---: |
| MIT | 94 |
| Apache-2.0 OR MIT | 13 |
| Apache-2.0 | 2 |
| ISC | 3 |
| BSD-3-Clause | 1 |
| Total | 113 |

As expressões são metadados, não parecer de compatibilidade. Uma expressão OR registra alternativas, não licença cumulativa. Verificar termos e avisos nos artefatos efetivamente utilizados antes de selecionar a alternativa aplicável e distribuir.

### Observações de integridade

- 39/39 entradas externas Python apresentam ao menos um hash SHA-256 no bloco; 436/436 crates externas apresentam checksum; 113/113 entradas externas npm apresentam campo integrity.
- As origens de registro declaradas são PyPI, crates.io e registry.npmjs.org. Não se verificou disponibilidade nem autenticidade das respostas de rede.
- O manifesto npm e a raiz do lock coincidem em nome, versão, dependências diretas e dependências de desenvolvimento. O manifesto Python contém três dependências de execução e três de desenvolvimento, presentes na raiz do lock; o Cargo tem sete dependências diretas contando build e alvo Linux. Reqwest 0.12.28 é direto no lock; 0.13.5 também consta como outra entrada resolvida.
- npm registra 108 entradas externas marcadas dev, 64 optional (categorias sobrepostas). Não confundir com inventário final do aplicativo.
- Nenhum hash foi comparado com download de pacote. Não foram avaliadas vulnerabilidades, titularidade do código próprio, cabeçalhos por arquivo, compatibilidade jurídica ou obrigação de redistribuição.

## Recursos de identidade

Busca por extensões comuns de mídia, fontes e modelos na árvore versionada, fora do Vault, identificou 18 imagens em caminhos de assets e ícones. Lista de caminhos (sem copiar conteúdo):

- `apps/backend/nexus/assets/nexus-desktop.png`
- `apps/desktop/src-tauri/icons/desktop/1024x1024.png`
- `apps/desktop/src-tauri/icons/desktop/128x128.png`
- `apps/desktop/src-tauri/icons/desktop/256x256.png`
- `apps/desktop/src-tauri/icons/desktop/32x32.png`
- `apps/desktop/src-tauri/icons/desktop/48x48.png`
- `apps/desktop/src-tauri/icons/desktop/512x512.png`
- `apps/desktop/src-tauri/icons/desktop/64x64.png`
- `apps/desktop/src-tauri/icons/icon.png`
- `apps/desktop/src-tauri/icons/original/nexus-spectral.webp`
- `apps/desktop/src-tauri/icons/tray/128x128.png`
- `apps/desktop/src-tauri/icons/tray/16x16.png`
- `apps/desktop/src-tauri/icons/tray/22x22.png`
- `apps/desktop/src-tauri/icons/tray/24x24.png`
- `apps/desktop/src-tauri/icons/tray/256x256.png`
- `apps/desktop/src-tauri/icons/tray/32x32.png`
- `apps/desktop/src-tauri/icons/tray/48x48.png`
- `apps/desktop/src-tauri/icons/tray/64x64.png`

A origem, titularidade e direito de distribuição desses arquivos não foram comprovados. Nenhum arquivo com extensão comum de pesos de modelo (.gguf, .safetensors ou .onnx) foi identificado nessa busca; isso não demonstra inexistência de modelos instalados, baixados, comprimidos ou armazenados externamente.

## Próximo gate — antes da concessão ou publicação

| Prioridade | Trabalho pendente | Evidência exigida |
| --- | --- | --- |
| P0 | Definir titularidade e escopo do código/documentos/identidade | Lista de arquivos e direitos, histórico de origem e autorização dos titulares. |
| P0 | Verificar as 475 entradas sem licença no lock | Metadados oficiais da versão exata, texto de licença e avisos do pacote; marcar ausência/conflito como pendente. |
| P0 | Confirmar as 113 declarações npm | Comparar metadados, textos, avisos e artefatos fixados. |
| P0 | Separar distribuição Linux e outros alvos | Fechamento real por release, plugins, bibliotecas nativas, modelos e mídia, com versões e hashes. |
| P0 | Emitir SBOM de release | Inventário estruturado por alvo e artefato, fontes, licenças declaradas/concluídas, dependências e evidências. |
| P0 | Avaliar compatibilidade e obrigações | Revisão jurídica qualificada, pacote de avisos e fontes exigidas, decisão do titular. |
| P1 | Verificar identidade e terceiros | Proveniência dos 18 recursos e de demais conteúdos distribuíveis; exclusão de dados privados. |

Todo P0 acima é uma condição para a etapa de licenciamento não uma alteração da prioridade de independência operacional V1. O procedimento é separado de CI e homologações de resistência. Nenhum item de licenciamento foi homologado nesta rodada. [Proposta R8](licensing-proposal-r8.md) e [deliberação](ratification-r8.md) seguem pendentes.
