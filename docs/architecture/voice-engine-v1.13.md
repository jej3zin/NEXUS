# NEXUS Voice Engine v1.13

O chat Foundation oferece ditado local, revisão da transcrição antes de
enviar, prévia de respostas com uma voz local e anúncio opcional de conclusão.
O campo de texto permanece disponível quando o sistema não oferece voz.

## Instalação no Linux

No Arch ou EndeavourOS, instale `alsa-utils` para `arecord` e `espeak-ng`
para síntese. O pacote `whisper-cpp` fornece `whisper-cli` para ditado.
O desktop procura os executáveis em `/usr/bin` e `/usr/local/bin`. Obtenha um
modelo local multilíngue compatível (por exemplo, `ggml-base.bin`) e passe
`NEXUS_WHISPER_MODEL` com seu caminho absoluto ao iniciar o desktop:

```bash
export NEXUS_WHISPER_MODEL="/caminho/absoluto/ggml-base.bin"
```

O reconhecimento usa CPU com duas threads. A síntese com eSpeak NG funciona
sem o modelo Whisper. Quando o provedor nativo está indisponível, o desktop
aceita reconhecimento Web Speech apenas se o WebView suportar
`processLocally`. A síntese Web Speech só lista vozes marcadas como locais.

## Uso

- Abra **Microfone**, ao lado de **Enviar**, para verificar as entradas ALSA disponíveis. A entrada padrão do sistema já vem selecionada. Você pode escolher um dispositivo físico detectado, selecionar o idioma e autorizar a
  captura em **Ativar microfone**. A gravação é iniciada apenas por esse botão.
  O áudio é mono a 16 kHz, com limite de 15 segundos. Use **Concluir ditado**
  para transcrever antes do limite ou **Cancelar ditado** para descartar.
- A transcrição entra no rascunho do chat com até 4.000 caracteres. Revise e
  envie pelo fluxo habitual. O envio fica indisponível durante o ditado.
- Em **Prévia de voz**, escolha voz, velocidade e volume. Digite um texto ou
  use **Usar resposta do chat na prévia**. Cada reprodução tem até 500
  caracteres e pode ser interrompida. Volume zero silencia a prévia.
- A voz e o volume são salvos por avatar. Com eSpeak NG, Ana e Arthur têm
  predefinições editáveis. O avatar Espectral começa sem voz selecionada.
- **Anunciar conclusão da resposta** está desligado por padrão. Quando
  ativado, só reproduz a frase fixa “A resposta está pronta.”, respeitando a
  voz e o volume escolhidos. A integração com notificações da Agenda (#28)
  e perfis do Armário (#31) depende dos eventos e contratos desses módulos.

## Limites e privacidade

O ditado nativo usa um diretório temporário privado, removido ao concluir,
falhar ou cancelar a operação. O áudio permanece no computador. A
transcrição local tem limite de 120 segundos, e a reprodução tem limite
de 90 segundos. O provedor nativo aceita uma operação por vez. O ditado
não autoriza ações nem altera as permissões do Guardian.

O teste nativo automatizado confirma os controles e a degradação para
texto. Microfone, transcrição com ruído, saída de áudio, negação de
permissão e cancelamento com dispositivos reais exigem teste no Linux alvo.

## Diagnóstico de redesenho no Linux

Se a janela só atualizar ao minimizar e restaurar, execute o desktop
com `NEXUS_WEBKIT_SOFTWARE=1`. A opção pede ao WebKitGTK que desative
a aceleração do WebView. O terminal registra a política retornada pelo
WebKitGTK. Repita a mesma troca de página e o mesmo envio com e sem essa
opção para comparar o comportamento. Ela não altera a execução do Ollama.

## Síntese neural opcional (V115)

A fala recebe texto normalizado, sem marcadores de Markdown. A conversa escrita permanece intacta. Para optar pelo Piper, o operador instala o CLI local revisado e os modelos ONNX com seus arquivos .onnx.json, ambos em caminhos absolutos. Configure no ambiente de usuário do serviço NEXUS_PIPER_BIN e, conforme a voz, NEXUS_PIPER_ANA_MODEL, NEXUS_PIPER_ARTHUR_MODEL ou NEXUS_PIPER_PT_MODEL. O motor não baixa modelos; para vozes não configuradas, mantém eSpeak NG. A compatibilidade do CLI (--length-scale, --volume, -m, -f), as licenças e a qualidade dos modelos precisam ser verificadas antes de aprovar a configuração. Síntese local por processo com limite de 60s, reprodução e limpeza existentes, Guardian preservado. Não é prova de naturalidade ou desempenho no hardware alvo.
