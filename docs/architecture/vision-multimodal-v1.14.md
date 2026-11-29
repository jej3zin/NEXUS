# NEXUS Vision & Multimodal Engine — proposta v1.14.0

## Objetivo
Interpretar imagens, vídeos, documentos e telas por processamento multimodal local e autorizado.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Adaptadores de modelos visuais e multimodais substituíveis
- [ ] Importação e análise limitada de imagens, vídeo e documentos
- [ ] Captura de tela e câmera somente com consentimento e indicador visível
- [ ] Fusão de texto, imagem, áudio e código com indicação de origem
- [ ] Limites de resolução, duração, memória e fallback textual
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #25 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/vision-multimodal-v1.14.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem captura oculta, vigilância invasiva, identificação biométrica indevida ou envio remoto sem autorização; conteúdo visual não concede permissões.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Fixtures multimodais, formatos inválidos, revogação de câmera, limites de memória, conteúdo não confiável e fallback.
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

## Inspeção local implementada

A seleção explícita de PNG lê apenas os 24 bytes iniciais e mostra nome,
tamanho e dimensões declaradas. Há limites de tamanho e resolução. O
arquivo não é decodificado, salvo ou enviado a um modelo. A análise
multimodal, outros formatos e captura continuam pendentes.
