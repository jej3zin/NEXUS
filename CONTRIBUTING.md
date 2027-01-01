# Contribuir para o NEXUS

O objetivo das contribuições é fortalecer a utilidade, independência, segurança e qualidade do NEXUS, sem comprometer o ambiente ativo do proprietário.

## Antes de começar

Leia a [Constituição vigente](vault/04-Decisions/Constituicao-NEXUS.md), [PQD-001](docs/governance/NEXUS-PQD-001.md), [AGENTS.md](AGENTS.md) e o [estado do licenciamento](LICENSING.md). Propostas de contribuição podem ser discutidas; a política de recebimento e licenciamento de código externo depende de decisão explícita dos responsáveis.

## Processo

1. Identifique o problema, a revisão de referência, os requisitos e o impacto.
2. Reconcilie a solução com componentes existentes; obtenha autorização de escopo.
3. Trabalhe em branch própria baseada em SHA conhecido. Não interfira em branches de homologação, serviços ou instalação ativa.
4. Acrescente documentação, testes positivos/negativos e regressões pertinentes.
5. Abra PR em rascunho com objetivo, escopo, arquivos, SHA, evidências, limites e rollback aplicável.
6. Aguarde revisão independente e homologação. Merge e implantação exigem autorização específica.

## Padrão de qualidade

Preserve Guardian, privacidade, compatibilidade local e PQD-001. Não introduza dependências sem justificar necessidade, origem, licença e impacto em recursos. Não publique dados pessoais, tokens ou logs privados. Diferencie sugestões, implementação e resultados comprovados. Para documentos, siga o [padrão editorial proposto](docs/editorial/standard.md).

Reporte problemas de segurança conforme [SECURITY.md](SECURITY.md). O [modelo de PR](.github/PULL_REQUEST_TEMPLATE.md) contém as verificações de entrega.
