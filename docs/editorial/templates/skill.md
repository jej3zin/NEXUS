# Modelo editorial — ficha de habilidade

Ficha de proposta ou apresentação de capacidade; não é o schema de cadastro nem define uma skill executável. Utilizar o [contrato Skills v1.2](../../architecture/skills-evolution-v1.2.md) para interfaces reais e o [catálogo editorial](../../skills/README.md) para classificação.

| Campo | Preenchimento |
| --- | --- |
| Nome / categoria | Nome legível; CAT editorial, se pertinente. |
| Identificador / versão | Somente um slug real confirmado ou indicação explícita de proposta. |
| Finalidade | Problema resolvido e resultado esperado. |
| Origem | Registro aprovado, referência, digest e versão quando aplicável. |
| Estado | Proposta, validada, aprovada, ativa ou retirada conforme contrato; não confundir com homologação. |
| Entrada e saída | Tipos, limites, exemplos originais e tratamento de dados. |
| Dependências | Operações e versões existentes e autorizadas; não inventar dependências. |
| Segurança | Autorizações, dados privados, efeitos, revogação e limites. |
| Recursos | Tempo, tamanho, CPU/RAM/VRAM/disco quando pertinentes; distinguir medido de estimado. |
| Avaliação | Fixtures positivas/negativas, regressão e evidências vinculadas ao SHA. |
| Aprovação / ativação | Ações separadas conforme contrato; responsável, evidência e versão. |
| Recuperação | Desativação e rollback de definição; não presumir reversão de efeitos externos. |

Propostas não alteram o catálogo ativo, não concedem privilégios e não iniciam implementação fora do escopo aprovado.
