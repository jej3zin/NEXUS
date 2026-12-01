# História e marcos do NEXUS

Registro cronológico narrativo, consolidado em 2026-12-01. Datas abaixo refletem os registros recuperados; criação exata do repositório e datas de cada decisão individual não foram auditadas.

| Data | Marco | Autoria/origem |
|---|---|---|
| 24/11/2026 | Nascimento conceitual do NEXUS e definição inicial de identidade. | Fundador; conversas do projeto |
| 25/11/2026 | Primeiro documento localizado; protótipo anterior com Planner/Executor, SQLite e aprovação humana. | Registros históricos |
| 27/11/2026 | Início da implementação Foundation v0.1.0; arquitetura, stack, diretórios e MVP aprovados. | Fundador e implementação |
| 29/11/2026 | Foundation definido como versão oficial; linhagem NX-001 → NX-002 e Neural Lab; identidade e memória histórica. | Fundador; issue #53 |
| 30/11/2026 | Direção visual oficial e UX espectral, validações e pedido de autovalidação do código na inicialização. | Fundador; #76–87 |
| 01/12/2026 | Análise comparativa Free Claude Code, llama.cpp, OpenCode; criação das 15 tarefas NV2 #88–102 e roadmap #103. | Solicitação do fundador; análise e registro no GitHub |

## Evolução técnica registrada
PRs históricas #2–10: núcleo, inteligência Ollama, memória, Guardian, agentes, aprendizado, recursos, plugins/MCP/APIs. #11–12: estabilização e preparação de release. #13–26: pesquisa/skills, planejamento, cognição/metacognição, memória avançada, Router, Linux, previsão, criatividade, identidade, autonomia, voz e visão. #27–39: expansão do roadmap. #47/#60: Developer local; #53: Neural Lab; #63: CI local; #64: Router; #86: migração de autodesenvolvimento. O histórico Git é a fonte dos commits e merges reais, e os estados podem mudar.

## Experiências de validação
- O fundador executou testes e smoke nativos em EndeavourOS, incluindo PRs #58/#61 e rodadas #64. Há registro histórico de 365 testes backend aprovados e dois avisos em uma revisão da #64. Não reaproveitar esse número como evidência para outro SHA.
- Houve falhas de integração e indisponibilidade de CI em rodadas anteriores. Corrigir causas, repetir validações no HEAD exato e distinguir testes simulados de execução real.
- A #87 relatou validações em Debian e CI no SHA 13e62f1; isso não é automaticamente validação nativa do computador do fundador.
- Aprendizado de projeto: preservar logs, controlar /tmp e recursos, garantir cancelamento e revogação, evitar código legado nas validações oficiais, não confundir revisão de branch com entrega em master.

## Manutenção histórica
Para novos marcos, guardar data/hora e fuso quando disponível, autor, decisão ou evento, referência de issue/PR/commit, descrição, evidência, estado e impacto. Manter origem do registro. O nascimento e identidade do NEXUS não mudam com versões, restaurações ou troca de modelo.

Em 01/12/2026 o fundador também aprovou as três ampliações documentais, a prioridade de estabilidade/implementação/validação e autorizou merge de trabalho pronto. Não equivale a aprovar trabalho incompleto.
