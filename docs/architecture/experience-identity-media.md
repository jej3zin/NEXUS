# Experiência, identidade e multimodalidade

**Referência editorial:** revisão `891c3ccb5ba87985ef3736e2f2b1f43e87ffbdc3`. Esta visão organiza as fontes referentes à interação do usuário. Não substitui decisões visuais aprovadas, não cria novos recursos e não certifica a instalação atual.

## Identidade e apresentação

| Fonte | Direção ou capacidade descrita | Limite |
| --- | --- | --- |
| [MVP v1.0](mvp-v1.0.md) / [Identity v1.11](identity-personality-v1.11.md) | Nome NEXUS, assinatura roxa, avatar espectral padrão; preferências de comunicação e formas abstratas locais descritas em incremento posterior. | O checklist inicial de identidade/personality não corresponde a todas as entregas posteriores. A aparência não confere autoridade, consciência, gênero biológico ou emoções reais. |
| [Ana — referência oficial](avatar-ana-official.md) | Direção de arte aprovada em 01/12/2026; preset opcional, representação e enquadramento facial/corpo inteiro pretendidos. | Aprovação visual não é implementação de modelo 3D real, rig, sincronização labial ou homologação. O documento de origem indica PNG original ainda não versionado. |
| [Ícones oficiais](official-app-icons.md) | Anel Espectral Neon Violeta aprovado em 14/12/2026 para desktop e tray. | A decisão anterior em 01/12 foi substituída e permanece histórica; arte/derivado não prova homologação do binário. |
| [Perfis v1.19](profiles-personalization-v1.19.md) | Armário, aparência, voz, efeitos de áudio e acessibilidade. | Apelido e aparência são independentes da identidade e das permissões; perfil na mesma conta não garante isolamento completo. |

## Voz, visão e mídia

| Fonte | Capacidade descrita | Limite |
| --- | --- | --- |
| [Voice v1.13](voice-engine-v1.13.md) | Ditado local com revisão antes de enviar, prévia de voz, anúncio opcional, eSpeak NG e Piper opcional configurado pelo operador. | Não baixa modelos automaticamente. O recurso de revisão de texto não autoriza ações; ruído, microfone, áudio e cancelamento exigem teste real. A qualidade e licença dos modelos devem ser verificadas. |
| [Vision v1.14](vision-multimodal-v1.14.md) | Anexos PNG/JPEG para modelo de visão local; TXT, Markdown e extração delimitada de PDF textual; prévia de câmera consentida. | Não oferece OCR para PDF digitalizado neste recorte, vídeos, Office ou captura de tela. Limite de 2 MiB por arquivo, 2048×2048 px para imagem e 10 páginas para PDF. Loopback do Ollama não atesta a política de rede do servidor. |
| [Câmera V116](native-camera-v116.md) | Alternativa GStreamer específica para /dev/video0, prévia em memória, sem áudio, arquivos ou inferência, com revogação e heartbeat. | Validação no equipamento registrado não demonstra suporte universal de câmera, suavidade física ou encerramento confirmado em todas as navegações. |
| [Música V117](native-music-v117.md) | Piloto de reprodução nativa opcional com MP3 limitado e pipeline fixo, modo WebKit alternativo. | Sem pausa/seek/visualizador no piloto; playing indica processo iniciado, não áudio audível. Reprodução externa sem travamentos não prova causa-raiz do WebKit nem funcionamento do piloto. |

A documentação de entrada está disponível em sete idiomas; isso não altera o idioma das conversas, políticas de voz ou modelos instalados. O [registro V120](v120-knowledge-integration.md) descreve uma candidata histórica de conciliação que manteve PT-BR no chat e anúncio de voz, com prévia multilíngue. Não usar esse registro para afirmar comportamento de outra revisão.

## Verificação

Para a candidata autorizada, registrar SHA, sistema e dispositivos, modelo e licença, consentimento da captura, revogação, fallback textual/estático, comportamento físico, recursos e acessibilidade. Não usar interface, arte aprovada ou resultado de teste simulado como evidência de execução audiovisual real.

Consultar [Constituição vigente](../../vault/04-Decisions/Constituicao-NEXUS.md), [PQD-001](../governance/NEXUS-PQD-001.md) e a [visão de segurança e privacidade](security-privacy.md).
