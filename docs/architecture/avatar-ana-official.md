# Ana — referência visual oficial do NEXUS

**Decisão do fundador:** aprovada em 01/12/2026. Escopo: direção de arte do preset Ana, não implementação de modelo 3D.

## Identidade visual aprovada
- Representação humanoide feminina adulta, estilizada em 3D, de corpo inteiro.
- Cabelo preto curto, corte bob assimétrico com franja lateral e mechas alongadas; olhos roxos obrigatórios; delineado escuro, batom escuro e expressão séria.
- Vestido preto de gola alta, sem mangas, fenda lateral e detalhes luminosos violetas discretos; acessórios escuros/violetas e sapatos pretos de salto. Estética gótica tecnológica elegante.
- O desenho aprovado é a referência do preset de fábrica Ana, não uma restrição a roupas ou acessórios personalizados. Nome NEXUS e cor identitária roxa permanecem protegidos.
- Ana é opcional; o avatar espectral continua padrão de fábrica. Arthur permanece independente. A voz feminina do preset é independente da aparência e configurável.

## Referência aprovada
Arte gerada em 01/12/2026, arquivo original `a_highly_detailed_photorealistic_cg_rendered_full.png`, SHA-256 `df27db628eacdde8784967e3e9dfac501608d7f61ec12e28bf5202a99790c827`. O PNG original ainda não está versionado no repositório. Não substituir a referência aprovada por outra arte sem revisão do fundador.

## Comportamento na tela inicial — esclarecimento do fundador (01/12/2026)
- Ao selecionar Ana, o rosto dela substitui o círculo espectral na área principal do avatar da tela inicial; não é apenas uma prévia no Armário.
- O usuário pode alternar entre enquadramento facial e visualização de corpo inteiro do mesmo avatar. O rosto é a apresentação inicial do preset humanoide.
- A representação selecionada recebe os estados e interações do avatar principal, preservando os controles globais de animações e os recursos do NEXUS.
- Ao restaurar o preset espectral, o círculo retorna. O espectral continua o padrão de fábrica; a troca é uma preferência de apresentação e não altera a identidade do sistema.
- Critérios de aceitação: selecionar Ana e verificar a substituição do círculo; alternar rosto/corpo inteiro sem trocar a identidade; restaurar o espectral; verificar comportamento offline e animações desativadas.

## Integração proposta (pendente)
- [ ] Versionar referência visual original e derivado otimizado local; validar a identidade e o hash do original.
- [ ] Exibir Ana no preset `ana` e no espelho virtual/Armário, mantendo seleção persistida e restauração do espectral.
- [ ] Produzir modelo 3D real com malha, texturas, rig, expressões e animações; avaliar GLB/glTF local, desempenho e fallback estático.
- [ ] Integrar estados ativo, ouvindo, falando, pensando e pesquisando; sincronização labial e opção global de desativar animações.
- [ ] Testar funcionamento offline, preservação dos olhos roxos, troca de avatar, reset, acessibilidade e desempenho no Linux.
- [ ] Revisar fidelidade visual com o fundador antes de substituir a referência por uma implementação final.

## Estado
Direção de arte aprovada. O preset `ana` existe em `apps/desktop/src/avatarPreferences.ts` e `AvatarPanel.tsx`; sua representação humanoide e os itens acima não foram implementados ou testados por este registro. Nenhuma mudança no avatar padrão.

Ver [identidade e personalidade](identity-personality-v1.11.md).
