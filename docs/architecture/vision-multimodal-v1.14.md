# NEXUS Vision & Multimodal Engine — proposta v1.14.0

**Leitura por recorte:** a expressão “documentos pendentes” no checklist amplo não elimina a extração de texto de TXT, Markdown e PDF textual descrita posteriormente. OCR, Office, vídeos e captura de tela permanecem fora do recorte; a validação nativa com modelo visual real continua pendente na fonte. Nenhum resultado de teste é acrescentado por esta nota.

## Objetivo
Interpretar imagens, vídeos, documentos e telas por processamento multimodal local e autorizado.

## Escopo e checklist
### Implementação registrada
- [x] Anexar PNG ou JPEG ao chat e analisar com um modelo Ollama local de visão.
- [x] Usar texto de arquivos TXT, Markdown e PDF como contexto de um modelo local.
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
Rascunho com anexos de imagem e texto implementados e validação nativa pendente.

## Inspeção local implementada

Arraste um arquivo para a janela ou use **Anexar arquivo** na barra do chat.
Em **Câmera e arquivos**, também é possível inspecionar um arquivo antes de
anexá-lo. Escreva uma pergunta e envie. A seleção por si só não envia o arquivo.
O limite é de 2 MiB por arquivo.

- PNG e JPEG exigem um modelo Ollama instalado que declare visão. O
  backend verifica o formato e limita a resolução a 2048 × 2048 px.
- TXT e Markdown são lidos como UTF-8 e funcionam com modelos de texto.
- PDF com texto usa `pdftotext` do Poppler e `prlimit` do util-linux no
  Linux. A extração é local e limitada às primeiras dez páginas, cinco
  segundos e 256 MiB de memória virtual. PDFs digitalizados precisam de
  OCR, que esta versão ainda não oferece.

Documentos fornecem até 12.000 caracteres como referência. O Guardian
exige `vision.analyze` ou `documents.read` além de `chat.generate`.
O modelo precisa estar instalado e o Ollama não pode marcá-lo como remoto.
O NEXUS encaminha a imagem ou o texto extraído apenas ao Ollama em loopback.
Ele não grava o anexo e não o inclui nos turnos seguintes. Para aplicar a
mesma política de rede ao próprio Ollama, execute-o com os serviços cloud
desativados.

Vídeos, arquivos Office e captura de tela continuam pendentes.

## Prévia de câmera

Em **Câmera e arquivos**, o NEXUS consulta as câmeras que o sistema
disponibiliza ao WebView. A opção inicial usa a câmera padrão. Se o sistema
ocultar nomes antes da permissão, abra a prévia uma vez para identificá-las.

A prévia pede acesso somente depois de **Ativar câmera**, sem áudio.
O vídeo fica no WebView, limitado a 640 × 480 e 15 quadros por segundo.
**Desativar câmera**, sair da página, ocultar a janela ou desconectar a
câmera encerra a captura. Anexar um arquivo continua disponível na mesma página.
