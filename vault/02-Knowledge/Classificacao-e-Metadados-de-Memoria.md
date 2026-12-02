# Classificação e metadados de memória

Requisito conceitual aprovado em 2026-12-01; implementação operacional pendente. Integrar memória avançada, Guardian, grafo e Timeline existentes, sem criar um banco paralelo.

## Classificação
- Fundamental: identidade, constituição, decisões oficiais.
- Estratégica: metas, projetos e planejamento.
- Aprendizado: conhecimento, resultados e experiências.
- Temporária: contexto passageiro e tarefas, com retenção configurável.
- Histórica: eventos e registros de referência, com estado de atualidade explícito.
- Confidencial: restrição transversal de acesso, não categoria que substitui as anteriores; exibir como filtro protegido quando autorizado.

Classificação automática é proposta revisável; não elevar automaticamente a autoridade de conteúdo nem conceder acesso. Separar etiquetas semânticas, estado de retenção, confiabilidade e política de acesso.

## Campos conceituais
ID estável; versão/schema; título/conteúdo; autor e origem; data de criação/atualização e fuso quando conhecido; referências/digests; classificação; estado (hipótese, confirmado, contestado, obsoleto); confiança e justificativa, distinguindo estimativa de medição; importância/relevância contextual; relações tipadas; revisões e motivo; escopo de acesso, retenção e consentimento. Campos desconhecidos são nulos/indeterminados, não inventados.

## Aceite operacional
Reutilizar schema existente e migrações transacionais; preservar registros anteriores; validar importações e campos; deduplicar por identidade/proveniência e tratar conflitos; controles aplicados antes de consulta/embeddings/grafo/exportação; filtros visuais sem vazamento de título, contagem ou relação confidencial; revisão humana para memórias fundamentais e sensíveis; histórico de revisão e exclusão coerentes com backup; testes negativos, cancelamento e revogação. A nota não é configuração executável.
