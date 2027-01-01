# NEXUS Identity & Personality — proposta v1.11.0

**Leitura por recorte:** estão registrados o checklist inicial, decisões de identidade visual e incrementos limitados de preferências de comunicação e avatar local. As decisões aprovadas não equivalem a implementação integral; para a evolução de perfis e Armário, consultar [v1.19](profiles-personalization-v1.19.md). Para ícones, a decisão vigente documentada encontra-se em [ícones oficiais](official-app-icons.md). Os registros originais abaixo permanecem preservados.

## Objetivo
Estabelecer identidade estável e comunicação adaptável, incluindo empatia funcional.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Registro versionado de identidade e diretrizes protegidas
- [ ] Preferências de estilo autorizadas e adaptação por contexto
- [ ] Comunicação empática sem alegar emoções ou consciência
- [ ] Revisão de mudanças de personalidade e consistência entre sessões
- [ ] Controles do usuário para consultar, editar e desativar personalização
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #22 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/identity-personality-v1.11.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Não manipular, incentivar dependência ou inferir atributos sensíveis sem base; preservar controle do usuário e objetivos protegidos.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Consistência entre sessões, alteração autorizada, reset, cenários de manipulação e privacidade.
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

## Identidade visual permanente — decisão aprovada

- NEXUS possui nome, identidade própria e continuidade entre versões e perfis.
- Roxo é a cor identitária oficial, imutável e padrão da marca, da interface e do avatar. A tonalidade exata e a paleta complementar ficam para futura especificação; nenhuma configuração, perfil, tema ou atualização de avatar pode substituir o roxo como assinatura identitária.
- Quando o avatar possui olhos, eles são sempre roxos. O avatar espectral padrão não tem anatomia humana nem precisa de olhos figurativos; sua assinatura circular roxa representa a identidade visual.
- Avatar personalizável: rosto, cabelo, vestuário, acessórios, estilo artístico, expressões, poses e aparência contextual podem variar sem descaracterizar a identidade fixa. A representação não implica consciência ou emoções reais.
- Separar atributos identitários protegidos de preferências mutáveis. Validar as invariantes ao criar, importar, selecionar, restaurar ou atualizar um avatar; recusar variantes incompatíveis sem perder a configuração anterior.
- O Armário, previsto na PR #31, será a interface de personalização no aplicativo Linux. A PR #12 registra a diretriz visual base, sem antecipar o Armário completo.
- Estado: decisão registrada; implementação, arte final, paleta exata e testes pendentes. O formato circular espectral padrão está definido.

## Identidade do sistema versus identidade de apresentação do avatar
O nome oficial NEXUS, a cor identitária roxa e os olhos roxos permanecem protegidos e imutáveis. Cada avatar pode ter um apelido de apresentação escolhido pelo usuário (por exemplo, Ana ou Arthur), sem alterar o nome, a identidade persistente, a memória, os objetivos ou as permissões do sistema. Aparência feminina, masculina, andrógina ou outra representação, voz e atributos corporais são personalizáveis e independentes entre si. A representação visual não implica gênero, corpo biológico ou sentimentos reais do sistema. Não inferir a aparência ou voz a partir do apelido. Requisito aprovado para implementação futura.

## Avatar oficial e predefinições — decisão aprovada
O avatar padrão de fábrica chama-se NEXUS: forma não humana, círculo espectral roxo semelhante à assinatura circular do nome e da logo. Não possui corpo humano nem olhos anatômicos. Restaurar o padrão retorna a essa apresentação. Ana (feminina) e Arthur (masculina) são predefinições opcionais disponíveis no Armário, com olhos roxos e atributos modificáveis. Nenhuma predefinição altera a identidade central NEXUS. A arte final, a tonalidade e a voz do avatar espectral ainda não foram definidas.

## Preferência de comunicação implementada

O chat oferece Padrão, Resumido e Passo a passo. O desktop guarda somente
o identificador da opção no armazenamento local do WebView. Selecionar
Padrão remove a preferência persistida. A API aceita apenas esses modos
predefinidos. Os modos personalizados acrescentam uma diretriz fixa ao
Ollama local, preservando a identificação NEXUS e a separação entre
instruções e referências recuperadas da memória.

A preferência altera instruções de apresentação. O texto gerado depende
do modelo local. Identidade visual, avatar, voz e perfis continuam
pendentes neste recorte.

## Avatar local

O painel Avatar do NEXUS oferece a forma Espectral padrão, as variantes
visuais Ana e Arthur, um apelido local e restauração do padrão. As formas
são abstratas e roxas, sem olhos anatômicos. O nome oficial permanece NEXUS.
O armazenamento local aceita apenas a variante e o apelido. Cor e nome
oficial não são lidos do armazenamento. Voz, importação de avatares e
integração com perfis e Armário permanecem em aberto.
