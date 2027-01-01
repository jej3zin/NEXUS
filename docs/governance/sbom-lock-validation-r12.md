# Validação de inventários CycloneDX por lock — R12

**Data:** 01/01/2027. **Estado:** PASS estrutural dos três inventários preliminares; coleta de licenças de artefatos e SBOM de release pendentes. Fonte: PR #169, SHA `1d4f02e897c4d7c42ee5a728ee6d4f745a62ed6e`. Complementa o [procedimento R11](sbom-preparation-r11.md) e a [evidência de licenças R11](license-evidence-r11.md).

## 1. Ambiente e escopo

A execução ocorreu em diretório descartável da sessão de auditoria, separado da instalação do usuário. Não havia Cargo nem cache Cargo/npm do Launcher. As seis fontes Git foram copiadas para a área isolada e conferidas por SHA de blob antes e depois. Utilizados Python 3.12.16, npm 11.21.3 e uv 0.13.15. Não houve instalação de dependências, acesso ao Launcher, download de pacotes, build, merge ou deploy. Os exportadores npm/uv foram executados com opção offline e caches isolados. O inventário Cargo foi gerado por conversor próprio de Cargo.lock V4, sem Cargo instalado e sem filtrar plataforma/features.

| Fonte | Blob verificado antes/depois |
| --- | --- |
| [pyproject.toml](../../apps/backend/pyproject.toml) | `70686274a6b0d5132926caf17c4741ac7f363bee` |
| [uv.lock](../../apps/backend/uv.lock) | `b56e26c77035a5190888609398b33041b4467c58` |
| [package.json](../../apps/desktop/package.json) | `5b19ae42329748db4b7549bdcb401b57c251dbb4` |
| [package-lock.json](../../apps/desktop/package-lock.json) | `31fffd624860d919f93f00c660607bf4d65ba236` |
| [Cargo.toml](../../apps/desktop/src-tauri/Cargo.toml) | `8a0c7a137768304a5f0c1c0d66a698f72aa65dbc` |
| [Cargo.lock](../../apps/desktop/src-tauri/Cargo.lock) | `c3a489e64538275bd8652c3c6acb09fef76b53b4` |

## 2. Resultados executados

| Inventário CycloneDX 1.5 | Componentes externos | Nós (incl. raiz) | Relações | Declarações de licença no JSON | Componentes com hash declarado |
| --- | ---: | ---: | ---: | ---: | ---: |
| npm, exportador nativo | 113 | 114 | 139 | 113 | 113 |
| uv, exportador nativo | 39 | 40 | 68 | 0 | 39 |
| Cargo, conversão do lock | 436 | 437 | 1.358 | 0 | 436 |
| **Total (inventários separados)** | **588** | **591** | **1.565** | **113** | **588** |

- npm e uv retornaram código de saída 0. O npm emitiu aviso de configuração de proxy do ambiente; o uv emitiu aviso de formato experimental. Nenhum aviso foi interpretado como aprovação de release.
- Comparação de conjuntos nome/versão: 588/588 entradas externas correspondem exatamente aos locks; zero ausências ou componentes adicionais.
- Validação dos três documentos com JSON Schema Draft 7, verificação de formatos e resolvedor local sem rede: zero erros. Esquemas oficiais obtidos de [CycloneDX/specification](https://github.com/CycloneDX/specification) por arquivo: bom-1.5 blob `d9c4d08031d45ecf0c4b2f6fcac8eeb8c9e78a65`; SPDX blob `566c4a32518c60778e55a56ccf71bf781320b279`; JSF blob `f46bfb1e52731ad1280123ff3e2bd29bd18d4bc2`.
- Zero identificadores duplicados, zero nós duplicados e zero referências sem destino nos grafos. Cada raiz é própria do inventário; não se afirma que npm e Cargo sejam dois produtos distintos.
- Hashes: 113/113 integridades npm, 39/39 conjuntos de hashes de referências de distribuição uv e 436/436 checksums Cargo coincidem com os locks. São comparações de **metadados**, não verificação criptográfica dos bytes dos pacotes baixados. O uv registra os hashes nas referências externas, não no campo de hash do componente.
- A saída npm usa nome de raiz `desktop` e bom-ref `nexus-desktop@1.1.0`; uv usa `nexus-backend`, Cargo usa `nexus-desktop`. As diferenças de representação não constituem troca de identidade.

## 3. Evidências preservadas

O pacote privado de evidências foi entregue separadamente da PR (arquivo `NEXUS_R12_Inventarios_Lock_CycloneDX.zip`, 94.262 bytes, SHA-256 `d19e2e42df6352f616167263821ee560809633a2e48e2119d7ecce2afef74638`). ZIP aberto e testado; contém os três JSONs originais, o conversor Cargo, README de escopo e manifesto SHA256SUMS. Nenhum desses JSONs é um lançamento ou documento de licença. Os hashes exatos abaixo vinculam o relatório aos resultados:

| Evidência | SHA-256 |
| --- | --- |
| npm-lock.cdx.json | `17b03d38697ae80f284585425ec44912f554d0e22d498d8856a9da86fac38925` |
| uv-lock.cdx.json | `87363327d4744b7960efc0b4e780c50b549164e52b1e404d9aaab144b01845f9` |
| cargo-lock.cdx.json | `c8aa009cfa9363b15994e7423579aeb11f263875a09c26da54bf9516565914b6` |
| build_rust_lock_inventory.py | `785683a9cf158948e41156b7aea6a2f48a0ada1642ba7a47c7c21ce27de60730` |

Os timestamps e serials gerados por npm/uv não são determinísticos; reexecutar os exportadores pode alterar o hash do JSON mesmo com o mesmo grafo. A PR permanece somente Markdown; o pacote é evidência privada, não artefato de distribuição.

## 4. Limitações e gate seguinte

- O PASS comprova conformidade estrutural com o schema e consistência com os locks. Não comprova segurança, licença efetiva, validade de proveniência ou conteúdo do pacote a distribuir.
- O conversor Cargo usou os vínculos explícitos no lock; não substitui `cargo metadata --locked --offline --filter-platform ...` de um alvo aprovado. As entradas condicionais, desenvolvimento e outros alvos continuam presentes. A tarefa de resolução do alvo permanece bloqueada pela ausência do ambiente Cargo e cache adequado na sessão.
- Nenhuma nova declaração de licença foi localizada pela geração dos inventários. Os valores R11 permanecem: 277/588 com declaração em pelo menos uma fonte; 311 Rust ainda sem declaração localizada e 111 npm sem corroboração externa. Nenhum arquivo de licença de pacote foi lido localmente.
- Para concluir, o responsável precisa aprovar coleta isolada em cache/artefatos de candidato real (com SHA, alvo, features e formato de distribuição fixados), obter os textos de licença, confrontar os bytes com os hashes, documentar componentes nativos/modelos/mídia, validar SBOM do pacote efetivo e obter revisão jurídica e independente. Não executar no Launcher ativo durante ensaios. Não alterar os locks ou instalar automaticamente dependências.
- A Constituição R2 e a licença do NEXUS continuam propostas, sem ratificação automática. Guardian, PQD-001, código e instalação ativa não foram modificados.

**Resultado R12: PASS estrutural do inventário de lock; BLOCKED para a conclusão de licença e SBOM de release, por ausência do ambiente/artefatos exatos de distribuição.**
