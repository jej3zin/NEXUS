# Erros e lições aprendidas

Inclusão aprovada em 2026-12-01. Incidentes históricos resumidos; verificar causa e versão antes de generalizar.
| Observação | Lição/controle |
|---|---|
| Timeouts de planejamento local | Separar latência real, limite de contexto e cancelamento; alinhar prazos e medir no hardware alvo. |
| HTTP 422/503 e conexão recusada | Validar contratos, modelo, serviço e mensagens de erro; falhar de modo explícito e seguro. |
| Tool budget exceeded e incompatibilidade de skill | Validar versões e orçamento antes de executar; evitar loops e repetição de efeitos. |
| /tmp cheio e problemas gráficos | Preflight de espaço, dependências e sessão; distinguir falha gráfica de backend. |
| CI indisponível ou evidências de SHA anterior | Registrar commit exato; não tratar testes antigos ou simulados como prova integral. |
| Foundation e legado coexistentes | Usar caminhos e banco corretos; inventariar e não ampliar legado. |

Para novos casos: data, contexto, SHA/modelo, sintomas, causa confirmada ou hipótese, correção, teste de regressão, resultado e lição revisada. Não atribuir causa sem evidência.
