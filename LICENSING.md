# Licenciamento do NEXUS — direção e condições de aplicação

**Estado:** direção de licenciamento autorizada para preparação: MPL-2.0 para código original elegível e CC BY-SA 4.0 para documentação pública original elegível, conforme [R13](docs/governance/ratification-r13.md). Aplicação condicionada à verificação de titularidade, dependências, artefatos e revisão jurídica competente. Este documento não é uma licença. A revisão de referência não contém um arquivo LICENSE identificado. Não se estabelece por este texto autorização de uso, cópia, distribuição, modificação ou comercialização.

## Escopo a verificar

O levantamento deve precisar os termos aplicáveis a:

- Código do núcleo, desktop, backend, SDK e ferramentas.
- Documentação, identidade visual, marca, personagens e recursos criativos.
- Modelos, pesos, serviços, bibliotecas e componentes de terceiros.
- Contribuições externas, distribuição de versões e eventual finalidade comercial.

A documentação de cada componente deve apontar aos termos realmente aplicáveis, sem presumir que todos compartilham a mesma licença. Dados pessoais, segredos e acervos privados não compõem uma oferta de distribuição por esta proposta.

## Próximos passos

Inventariar titularidade e dependências; avaliar compatibilidade dos termos da direção autorizada; adicionar textos integrais das licenças e avisos pertinentes somente após revisão e autorização de aplicação. Não inserir uma licença padronizada antes desses gates.

A [Constituição](vault/04-Decisions/Constituicao-NEXUS.md) define governança do projeto; não substitui uma licença de software. A [contribuição](CONTRIBUTING.md) não implica concessão de direitos.

## Proposta e direção registrada

A [proposta R8](docs/governance/licensing-proposal-r8.md) recomenda uma opção por classe de material, compara alternativas e explicita verificações de titularidade e dependências. Ainda não estabelece licença. O [registro R8](docs/governance/ratification-r8.md) mantém a decisão separada da ratificação constitucional; [R13](docs/governance/ratification-r13.md) registra a direção posterior.

## Inventário de dependências

O [levantamento R9](docs/governance/dependency-inventory-r9.md) e o [registro de versões fixadas](docs/governance/dependency-register-r9.md) contabilizam os três locks da revisão de referência, sem confundir licença declarada com licença verificada ou inventário de release. A verificação de titularidade e a aplicação efetiva continuam pendentes.

## Conferência externa de declarações

A [evidência R10](docs/governance/license-evidence-r10.md) associa declarações de licença às versões pesquisadas, discrimina consultas não conclusivas e registra limites. Não certifica compatibilidade ou concede direitos; os resultados R9 continuam como inventário histórico.

## Coleta por artefato

A [conferência R11](docs/governance/license-evidence-r11.md) amplia o registro e lista todas as lacunas restantes. O [procedimento de SBOM R11](docs/governance/sbom-preparation-r11.md) é preparação para coleta futura isolada; não foi executado nem produz um SBOM de release validado.

## Validação dos inventários de lock

O [relatório R12](docs/governance/sbom-lock-validation-r12.md) registra a geração e validação estrutural dos três inventários CycloneDX, incluindo o grafo derivado de Cargo.lock e os hashes dos resultados. Nenhum deles representa SBOM de release ou conclusão de licenciamento.
