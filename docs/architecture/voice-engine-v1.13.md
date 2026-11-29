# NEXUS Voice Engine — proposta v1.13.0

## Objetivo
Oferecer interação verbal local com reconhecimento e síntese de voz.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Adaptadores substituíveis de STT e TTS locais
- [ ] Captura de microfone mediante consentimento e indicação visível
- [ ] Push-to-talk, transcrição, reprodução e interrupção
- [ ] Seleção de idioma, voz e parâmetros de recursos
- [ ] Integração com chat e interface acessível; fallback textual
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #24 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/voice-engine-v1.13.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Microfone desligado por padrão, sem gravação oculta ou envio remoto; voz não é autenticação suficiente para ações críticas.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Áudios de teste, ruído, latência, cancelamento, negação de microfone, fallback e uso de recursos.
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

## Voz do avatar em eventos do aplicativo
Permitir usar a voz configurada do avatar NEXUS como alternativa aos sons convencionais de notificação e conclusão de tarefas. A geração e reprodução devem ser locais por padrão, com autorização separada para qualquer provedor remoto. Respeitar volume, silêncio, cancelamento e preferências de acessibilidade. Quando a voz estiver desabilitada ou indisponível, usar som convencional apenas se autorizado, ou permanecer em silêncio. Não falar conteúdo sensível de notificações por padrão. Integração com #28 e #31. Requisito registrado; implementação e testes pendentes.

## Voz personalizável por avatar
Permitir ao usuário escolher uma voz feminina, masculina ou outra voz disponível, independentemente da aparência e do apelido do avatar. A seleção poderá ser associada a uma aparência salva no Armário (#31) e utilizada em diálogo e feedback sonoro, respeitando preferências de áudio, silêncio e privacidade. Modelos e vozes locais por padrão; verificar licença e consentimento para vozes de pessoas reais. Não definir voz padrão sem decisão posterior. Implementação e testes pendentes.

## Vozes das predefinições oficiais
Ana terá voz feminina como predefinição editável; Arthur terá voz masculina como predefinição editável. O avatar padrão NEXUS é um círculo espectral não humano; sua voz inicial ainda não foi definida. A escolha de voz não altera a identidade central.

## Prévia implementada

A prévia sintetiza até 500 caracteres após clicar em Ouvir. A interface
só lista vozes que o WebView identifica como locais e permite interromper
a reprodução. Em sistemas sem voz local, o chat textual segue disponível.

## Ditado e resposta falada no chat

Abra o ícone **Microfone** ao lado de **Enviar**. Se o WebView oferecer
reconhecimento local, selecione o idioma, clique em **Ativar microfone** e fale. **Concluir ditado** finaliza a captura, e
**Cancelar ditado** descarta o resultado. A captura tem limite de 15 segundos
e a transcrição entra como rascunho editável de até 4.000 caracteres.
A ação **Enviar** continua explícita e usa o fluxo normal do chat.

O ditado requer um mecanismo Web Speech que exponha e aceite
`processLocally`, além do pacote local do idioma. WebViews Linux podem
não oferecer essa API. O aplicativo mantém o campo de texto disponível
nessa situação e não inicia um provedor remoto. O aplicativo não salva áudio.

**Usar resposta do chat na prévia** copia até 500 caracteres da última
resposta concluída. Escolha uma voz instalada e a velocidade, depois use
**Ouvir prévia** ou **Parar áudio**. Automações de voz de avatar e
notificações dependem das integrações documentadas acima.
