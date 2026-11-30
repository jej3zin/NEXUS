# NEXUS Vision & Multimodal Engine — proposta v1.14.0

## Objetivo
Interpretar imagens, vídeos, documentos e telas por processamento multimodal local e autorizado.

## Escopo e checklist
### Implementação registrada
- [x] Anexar PNG ao chat e analisar com modelo Ollama local que declara suporte a visão.
- [x] Prévia local de câmera após ativação explícita.

### Implementação prevista
- [ ] Adaptadores de modelos visuais e multimodais substituíveis
- [ ] Importação e análise limitada de imagens, vídeo e documentos
- [ ] Captura de tela e câmera somente com consentimento e indicador visível
- [ ] Fusão de texto, imagem, áudio e código com indicação de origem
- [ ] Limites de resolução, duração, memória e fallback textual
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Vídeo, documentos, captura de tela e validação no Tauri com um modelo visual real ainda pendentes.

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

A suíte Foundation e os testes do adaptador Ollama simulado cobrem envio, limites, rejeição de modelos remotos e autorização.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho com análise de PNG implementada e validação nativa pendente.

## Inspeção local implementada

Selecionar um PNG mostra nome, tamanho e dimensões declaradas. Para
analisá-lo, use **Anexar PNG ao chat**, selecione um modelo Ollama local
com suporte a visão, escreva uma pergunta e envie. O arquivo só entra na
requisição ao enviar. O backend valida os chunks e seus CRCs, limita a
entrada a 2 MiB e 2048 × 2048 px e recusa PNG animado.

O Guardian exige a permissão `vision.analyze` além de `chat.generate`.
O modelo precisa estar instalado, declarar a capacidade `vision` e não
estar marcado como remoto no Ollama. A imagem segue apenas para o serviço
Ollama em loopback. O NEXUS não grava o arquivo nem retransmite o anexo
no histórico do chat. Use Ollama com suporte a serviços cloud desativado
se quiser aplicar a mesma política ao próprio provedor.

Vídeos, documentos e captura de tela continuam pendentes.

## Prévia de câmera

Em **Câmera e imagens**, o NEXUS consulta as câmeras que o sistema
disponibiliza ao WebView. A opção inicial usa a câmera padrão. Se o sistema
ocultar nomes antes da permissão, abra a prévia uma vez para identificá-las.

A prévia pede acesso somente depois de **Ativar câmera**, sem áudio.
O vídeo fica no WebView, limitado a 640 × 480 e 15 quadros por segundo.
**Desativar câmera**, sair da página, ocultar a janela ou desconectar a
câmera encerra a captura. Importar um PNG continua disponível na mesma página.
