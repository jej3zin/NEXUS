# NEXUS — logos oficiais do aplicativo e da bandeja

## Decisão aprovada pelo fundador

Aprovada em 01/12/2026. As duas artes geradas e aprovadas nesta conversa são referências oficiais, derivadas da assinatura espectral da tela inicial. Não confundir logo estática com avatar animado. A seleção de Ana, Arthur ou Espectral não altera a logo do aplicativo.

- Desktop APP: espectro de anéis luminosos roxos, núcleo branco central, fundo escuro quadrado com cantos arredondados e contorno violeta; sem texto. Usar no menu, lançador, barra de tarefas e distribuição Linux.
- Tray: espectro de anéis roxos e núcleo branco em fundo transparente, sem moldura ou texto; priorizar legibilidade em tamanho pequeno.

## Referências originais aprovadas

| Uso | Arquivo original | SHA-256 |
| --- | --- | --- |
| Desktop | vórtice_espectral_neon_violeta.png | b8973bfe157f7b6e91c3c033278851bbda9029d7d9cce5be70b579e784d9dcde |
| Tray | ícone_orbital_neon_violeta.png | ebd97e793765c3440f657465e95f2544c827582d80c72a6faaed02de4cf7e845 |

Ambos os originais têm 1254 × 1254 pixels. Um pacote de derivados PNG foi preparado fora do repositório, com os originais preservados. Os binários não estão incluídos neste commit.

## Implementação e aceitação (pendentes)

- [ ] Versionar os originais e derivados em `apps/desktop/src-tauri/icons/`, conferindo os hashes dos originais. Desktop: 32, 48, 64, 128, 256, 512 e 1024 px; tray: 16, 22, 24, 32, 48, 64, 128 e 256 px.
- [ ] Configurar ícones da Foundation atual no Tauri 2 e empacotamento Linux, sem alterar o código legado.
- [ ] Integrar a tray com a arte transparente, verificando legibilidade em temas claros e escuros. Ajustes de escala não devem alterar o desenho aprovado.
- [ ] Validar menu, lançador, barra de tarefas, janela e bandeja em Linux; testar Wayland e X11 quando disponíveis. Não presumir compatibilidade de todos os ambientes.
- [ ] Garantir funcionamento offline e invariância das logos durante troca de avatar.
- [ ] Registrar evidências e resultados da validação antes do merge da implementação.

## Estado

Direção de arte aprovada. Este registro é documental: não ativa empacotamento, não instala a tray e não afirma que os recursos foram implementados ou testados. A logo legada permanece intacta.
