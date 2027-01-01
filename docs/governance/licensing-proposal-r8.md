# Proposta de licenciamento — R8

**Estado:** recomendação técnica para deliberação, não concessão de direitos. Data: 01/01/2027. Base documental: `c578a6ed066565fbf7ee00a5ea1a0c1f71a9fe89`. A [política de estado](../../LICENSING.md) permanece aplicável. Esta proposta não constitui parecer jurídico, licença ou autorização de distribuição.

## 1. Objetivo

Permitir continuidade do software sem dependência exclusiva de um fornecedor, incentivar melhorias retornáveis, preservar interoperabilidade e distinguir claramente código, documentação, identidade, componentes de terceiros e dados. A decisão pertence aos titulares dos direitos; aprovação de uma direção pelo fundador não comprova por si só a cadeia de titularidade.

## 2. Inventário preliminar

A árvore Git da revisão acima não apresentou arquivo com nome LICENSE, COPYING ou COPYRIGHT identificado por busca de caminho. Isso não comprova ausência de termos em cabeçalhos, arquivos incorporados, histórico ou dependências. Foram consultados três manifestos de primeiro nível: nenhum declara campo de licença do próprio pacote.

| Área | Fonte ou caminho | Situação |
| --- | --- | --- |
| Backend Python | [pyproject.toml](../../apps/backend/pyproject.toml), [uv.lock](../../apps/backend/uv.lock) | Manifesto consultado; licenças transitivas e lock ainda não auditados. |
| Desktop web | [package.json](../../apps/desktop/package.json), [package-lock.json](../../apps/desktop/package-lock.json) | Manifesto consultado; pacote marcado privado no npm, o que não define licença. |
| Desktop nativo | [Cargo.toml](../../apps/desktop/src-tauri/Cargo.toml), [Cargo.lock](../../apps/desktop/src-tauri/Cargo.lock) | Manifesto consultado; licenças transitivas, bibliotecas de sistema e artefatos não auditados. |
| SDK e ferramentas | [SDK](../../packages/sdk), scripts | Levantar titularidade e dependências por arquivo e artefato. |
| Documentação e idiomas | [índice](../README.md), [localizações](../i18n/README.md) | Separar conteúdo original autorizado de fontes, citações e registros. |
| Modelos, pesos e integrações | [ecossistema](../ECOSYSTEM.md) | Cada modelo, peso e componente possui condições próprias; inventário exato por versão/digest pendente. |
| Identidade e mídia | [design e experiência](../architecture/experience-identity-media.md) | Identificar marca, logotipos, personagens, vozes, fontes e direitos de criação/uso. |
| Vault, logs, checkpoints e dados pessoais | Escopo privado | Excluir da oferta pública; nenhuma inspeção indiscriminada, cópia ou publicação autorizada. |

## 3. Alternativas para o código original

| Alternativa | Vantagem | Limitação relevante |
| --- | --- | --- |
| Apache-2.0 | Adoção e integração amplas; concessão explícita de patente nos termos da licença. | Não exige a publicação de todas as modificações. |
| MPL-2.0 | Reciprocidade por arquivo coberto quando distribuído; permite combinar arquivos separados sob outros termos. | Não exige abrir todo produto combinado nem alterações apenas usadas como serviço. |
| AGPL-3.0 | Copyleft mais amplo; a seção 13 exige oferta do código correspondente a usuários que interagem remotamente com uma versão modificada nas condições da licença. | Maior atrito de integração e obrigações de compatibilidade/distribuição; não proíbe uso comercial. |

**Recomendação preliminar: MPL-2.0** para o código original elegível do núcleo, desktop, backend, SDK e ferramentas próprios. Equilibra retorno de alterações distribuídas e interoperabilidade de uma aplicação local-first. Se o fundador preferir reciprocidade mais forte em versões modificadas oferecidas por rede, avaliar AGPL-3.0 antes da decisão. Apache-2.0 é alternativa se adoção permissiva tiver prioridade. Não é proposta de licença dupla nem autorização de relicenciamento.

Nenhuma dessas licenças garante sobrevivência do projeto, bloqueia ataques, impede toda apropriação privada ou obriga terceiros a conservar Guardian, Constituição ou governança das versões oficiais. Segurança e autenticidade de releases exigem controles independentes. Se a intenção for restringir comercialização ou setores de uso, tratar isso como outra decisão; tais restrições são incompatíveis com a definição de código aberto da OSI.

## 4. Separação por material

| Material | Proposta, condicionada à verificação de direitos |
| --- | --- |
| Código original elegível | MPL-2.0; identificar arquivos cobertos, exceções verificadas e distribuição do código correspondente. |
| Documentação pública original, inclusive traduções elegíveis | CC BY-SA 4.0 para compartilhamento e adaptações com atribuição e reciprocidade, inclusive uso comercial. Não aplicar a trechos de código automaticamente: identificar termos próprios. |
| Marca, nomes distintivos, logotipos, personagens, áudio/arte | Não incluir automaticamente nas licenças de código ou documentação; avaliar direitos e política de uso separadamente, sem afirmar registro de marca. |
| Dependências, modelos, datasets, fontes e mídia de terceiros | Preservar termos originais; verificar permissões de distribuição por artefato. Não relicenciar em bloco. |
| Vault privado, tokens, evidências sensíveis e dados de usuários | Excluir da distribuição pública; verificar exposição, consentimento, integridade e retenção antes de qualquer publicação. |
| Resultados gerados por NEXUS | Não impor licença automática; avaliar direitos aplicáveis às entradas, serviços, modelos e resultados. |

Não presumir que publicação anterior em um repositório equivale a licença de código aberto. As permissões já existentes por lei ou licença de terceiros não são removidas por esta proposta.

## 5. Fluxo prévio à aplicação

1. Registrar autorização separada do fundador para o modelo de licença, o escopo e a fase de execução; verificar direitos dos contribuidores anteriores e eventuais origens externas.
2. Inventariar arquivos elegíveis, dependências diretas e transitivas, binários, modelos e assets; gerar SBOM por alvo de distribuição e registrar licenças, versões, origens e obrigações. Valores ausentes ou conflitantes bloqueiam a inclusão afetada até esclarecimento.
3. Avaliar compatibilidade da combinação efetivamente distribuída e dos respectivos termos, com revisão jurídica qualificada antes de concessão pública.
4. Em uma alteração isolada posterior, preparar textos oficiais integrais, avisos, identificadores SPDX quando apropriado, metadados de pacotes, política de contribuições e registro de exceções. Não substituir termos de terceiros. Considerar declaração de origem por contribuição (DCO) como opção, sem presumir transferência de titularidade.
5. Verificar o pacote de distribuição (incluindo documentação, código correspondente quando exigido, avisos e exclusão de dados privados); realizar revisão independente e obter autorização de publicação. Atualizar as sete apresentações quando os termos forem efetivos, distinguindo tradução informativa de texto legal aplicável.
6. Preservar [Guardian e PQD-001](NEXUS-PQD-001.md). Nada nesta política de distribuição concede autoridade de runtime ou restringe o desligamento pelo proprietário.

## 6. Fontes primárias consultadas

- [Mozilla Public License 2.0](https://www.mozilla.org/en-US/MPL/2.0/) (seções 2 e 3) e [FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/).
- [Apache License 2.0](https://apache.org/licenses/LICENSE-2.0.html) (seções 2–4 e 6).
- [GNU Affero GPL v3, texto na OSI](https://opensource.org/license/agpl-3.0) (seção 13).
- [Creative Commons BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) e [FAQ](https://creativecommons.org/faq/) (distinção de software e marcas).
- [Definição de código aberto](https://opensource.org/osd) (redistribuição, derivados e não discriminação).

**Decisão:** pendente. Nenhuma licença aplicada nesta rodada; nenhum arquivo LICENSE ou metadado de licença modificado. O [registro de deliberação R8](ratification-r8.md) separa a aprovação constitucional da decisão de licenciamento.
