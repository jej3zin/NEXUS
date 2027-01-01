# NEXUS Predictive Intelligence — proposta v1.9.0

**Leitura por recorte:** o checklist inicial descreve a proposta ampla. A seção posterior “Avaliação retrospectiva implementada” descreve um incremento de avaliação sob demanda, não a conclusão do motor de previsão. Não há coleta contínua, alertas ou comprovação independente dos dados declarados nessa implementação. Os estados históricos e critérios originais abaixo permanecem preservados.

## Objetivo
Antecipar problemas e avaliar cenários por previsões probabilísticas e consciência situacional autorizada.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Registro de sinais observáveis, fontes e horizonte temporal
- [ ] Estimativas probabilísticas, cenários alternativos e intervalos de incerteza
- [ ] Detecção de mudanças e alertas de risco com limites
- [ ] Avaliação retrospectiva, calibração e revisão de previsões
- [ ] Integração com recursos, projetos e planejamento
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #20 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/predictive-intelligence-v1.9.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem vigilância invasiva; coleta consentida e mínima; nenhuma previsão concede autorização para agir.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Backtests sem vazamento temporal, sinais incompletos, falsos alarmes, calibração e revogação de fontes.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no Linux alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Primeiro recorte proposto

Reutilizar o registro de previsões e a calibração por coorte do Cognition
Engine. O primeiro fluxo usa observações locais explicitamente fornecidas
pelo usuário para uma previsão binária de projeto ou capacidade. Cada
observação registra fonte, instante de observação e valor. Cada previsão
registra o instante de corte e o prazo em que o resultado pode ser observado.

Na avaliação retrospectiva, aceitar apenas observações disponíveis até o
instante de corte. Registrar o resultado separadamente depois do prazo.
Relatar abstinência quando faltarem sinais ou amostras. Comparar Brier e
calibração por coorte usando a mesma janela de avaliação. Incluir testes
para observações futuras, fontes revogadas, dados insuficientes e resultados
fora do horizonte.

A primeira entrega é uma avaliação sob demanda sem coleta contínua.
Uma previsão não altera o estado de um projeto, inicia ações ou envia alertas.

## Avaliação retrospectiva implementada

O painel Cognição oferece avaliação retrospectiva sob demanda pela rota local
autenticada `POST /api/v1/cognition/backtest` e exige `cognition.analyze` do
Guardian. O lote contém uma coorte e até 100 previsões informadas pelo usuário,
com até 10 observações por previsão. Cada previsão exige um `case_id` único
no lote para impedir que a repetição do mesmo identificador infle a amostra.
As datas incluem fuso horário. A hora em
que cada observação se tornou disponível deve estar entre a hora da observação
e o corte da previsão. O resultado precisa ter sido observado do horizonte até
a data da avaliação. Casos com fontes declaradas revogadas são excluídos.

A resposta informa o motivo de cada exclusão e reaproveita Brier e calibração
por coorte. Menos de 20 resultados elegíveis geram abstinência. A ferramenta
avalia as probabilidades e datas declaradas. A origem dos dados e o cálculo
original da probabilidade dependem do usuário. A operação não persiste dados,
coleta sinais automaticamente ou produz alertas.
