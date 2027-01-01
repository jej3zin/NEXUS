# Preparação de SBOM por artefato — R11

**Estado:** procedimento proposto, não executado. Não é um SBOM de release. Vinculado à revisão documental `c432b592aca4196fbf5877261d74746a7e9e96a0` e à [evidência R11](license-evidence-r11.md). A Constituição vigente, Guardian e PQD-001 não são alterados.

## 1. Escopo

Um inventário de lock informa o universo de dependências resolvidas, incluindo desenvolvimento e plataformas distintas. Um SBOM de release precisa descrever os componentes efetivos do artefato a publicar, seus relacionamentos, versões, identificadores, licenças e evidências. Separar backend Python, frontend empacotado, binário Tauri, dependências nativas, instalador, modelos, mídia e documentação.

## 2. Coleta sem interferência operacional

- Fixar SHA do candidato de release (não esta PR documental), alvo real, formato de distribuição, features e versões das ferramentas.
- Trabalhar em cópia isolada e descartável, com caches de pacotes já autorizados separados ou copiados somente para leitura de fontes. Não acessar Vault, credenciais, dados privados, banco ativo ou instalações do usuário.
- Conferir hashes dos locks antes e depois. Proibir atualização, rede automática, instalação de dependências, scripts de lifecycle e build durante a coleta de metadados. Se o cache for insuficiente, registrar bloqueio em vez de procurar versões aproximadas. Obter autorização específica para qualquer coleta de artefatos ausentes.

## 3. Comandos candidatos de geração de inventários

Exemplos a executar somente pelo responsável autorizado, dentro da cópia isolada, com as versões de ferramenta e flags previamente verificadas. As saídas são intermediárias de dependências, não SBOM homologado de release. A disponibilidade do cache e das ferramentas pode impedir a execução.

| Ecossistema | Comando candidato na pasta do manifesto | Saída e restrição |
| --- | --- | --- |
| Rust | `cargo metadata --format-version 1 --locked --offline --filter-platform x86_64-unknown-linux-gnu` | Grafo resolvido para alvo de referência, com metadados de licença. Conferir features e alvo reais; falha por cache ausente é bloqueio. Nenhuma compilação pretendida. |
| npm | `npm sbom --sbom-format cyclonedx --package-lock-only --offline` | SBOM preliminar baseado só no lock; não examina bundle nem licença do conteúdo do pacote. |
| Python/uv | `uv export --locked --offline --format cyclonedx1.5` | Exportação preliminar do lock com marcadores; formato ainda descrito como preview na fonte consultada. Se a versão instalada não suportar a opção, não atualizar automaticamente. |

Fontes: [Cargo metadata](https://doc.rust-lang.org/cargo/commands/cargo-metadata.html), [npm sbom](https://docs.npmjs.com/cli/v11/commands/npm-sbom/), [uv export](https://docs.astral.sh/uv/concepts/projects/export/). O ambiente do launcher ativo não foi consultado e esses comandos não foram executados. Não usar o alvo Linux exemplificado para inferir suporte ou homologação de outras plataformas.

## 4. Validação de direitos por componente

- Para cada entrada real: comparar nome/versão, fonte e digest do artefato com o lock; ler manifesto, metadados de distribuição, LICENSE/COPYING/NOTICE e condições de subcomponentes, sem executar código do pacote.
- Manter campos separados: licença declarada pelo fornecedor, licença verificada nos arquivos, licença concluída pelo responsável, justificativa, proveniência, digest, status, obrigações e referência ao texto. Declaração ausente ou conflito permanece pendente; nunca inventar SPDX.
- Registrar escopo por arquivo quando a declaração for diferente entre código, dados, marca, mídia ou testes. Não copiar textos de licença sem verificar a versão aplicável.
- Comparar com o pacote realmente produzido: conteúdo do instalador e frontend, bibliotecas nativas incluídas versus fornecidas pelo sistema, dependências por plataforma e opção, assets, fontes e modelos. Não presumir que todos os componentes do lock estão embarcados ou que nenhuma dependência externa está ausente.

## 5. Critérios de aceite

| Critério | Evidência para revisão |
| --- | --- |
| Rastreabilidade | SHA, alvo, features, ferramenta, hashes dos locks e do artefato; origem de cada componente. |
| Escopo real | Grafo de componentes efetivos por artefato, separando desenvolvimento, plataforma e sistema. |
| Licenças | Texto e declarações comparados, exceções identificadas e lacunas explícitas. |
| Formato | SBOM estruturado validado conforme a versão do schema adotado; IDs únicos e relações resolvidas. |
| Distribuição | Avisos, atribuição, disponibilização de fontes quando exigida e direitos de terceiros revisados. |
| Privacidade | Ausência de tokens, dados pessoais, caminhos sensíveis e conteúdo privado nas evidências publicáveis. |
| Homologação | Revisão independente e competente, decisão expressa do titular e autorização de publicação separada; PQD-001 aplicável. |

Não promover SBOM a release se faltarem evidências. A proposta MPL-2.0 continua em deliberação, não constitui licença nem compromisso de compatibilidade.
