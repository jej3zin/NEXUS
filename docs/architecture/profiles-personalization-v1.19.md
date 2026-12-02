# NEXUS Profiles & Personalization — proposta v1.19.0

## Objetivo
Oferecer perfis isolados e preferências configuráveis, com modos de funcionamento adaptativos.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Perfis locais com separação de dados, memória e permissões
- [ ] Preferências explícitas, editáveis e exportáveis
- [ ] Modos econômico, equilibrado, desempenho, offline, privado e desenvolvimento
- [ ] Troca de perfil com limpeza de contexto e validação de permissões
- [ ] Configurações de retenção, acessibilidade e painel de gerenciamento
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #30 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/profiles-personalization-v1.19.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Impedir vazamento entre perfis; personalização não amplia permissões nem infere dados sensíveis sem autorização.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Testes de isolamento, troca de perfil, reset, exportação, migração, acessibilidade e aplicação de modos.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no ambiente alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Armário — personalização do avatar (decisão aprovada)

Prever uma seção denominada **Armário** no aplicativo desktop Linux (React/Tauri), acessível pela interface de personalização. A seção permite visualizar, selecionar, combinar e modificar aspectos permitidos do avatar NEXUS, incluindo vestuário, acessórios, cabelo, rosto, estilo, poses e expressões. Prever visualização antes da aplicação, seleção de aparências salvas e retorno ao avatar padrão. Persistir preferências e recursos localmente; respeitar isolamento entre perfis quando aplicável.

A cor identitária roxa e os olhos roxos, quando presentes, são invariantes protegidas da PR #23. O Armário não oferece controles para alterá-los nem permite que temas, variantes importadas, restauração ou troca de perfil os substituam. Variantes incompatíveis devem ser recusadas preservando o avatar anterior. Recursos externos somente após autorização, validação de formato, licença e segurança; não executar código proveniente de assets. Não definir gênero, estilo definitivo ou paleta hexadecimal sem aprovação posterior.

Estado: requisito registrado para implementação futura; nenhum componente de interface ou funcionalidade implementado neste momento.

## Personalização de movimento e áudio no aplicativo Linux
- Configuração de animações de navegação: permitir ativar/desativar completamente transições e movimentos decorativos; respeitar movimento reduzido do sistema quando disponível. Não depender exclusivamente de animações para comunicar estados.
- Configurações de áudio: ativar/desativar efeitos globalmente, controlar volume e selecionar efeitos por categoria (cliques, conclusão de tarefas, notificações).
- Permitir sons convencionais personalizados e, para notificações e conclusão de tarefas, voz do avatar via #25; oferecer pré-visualização iniciada pelo usuário e opção silenciosa. Persistir preferências localmente; respeitar isolamento entre perfis e não alterar a identidade visual fixa.
- Validar formatos e licenças de recursos importados, evitar reprodução automática durante importação e não executar código de assets. Sem transmissão externa por padrão.
- Testar preferências, acessibilidade, fallback, volume, silenciamento e persistência entre sessões. Estilo de animação, sons iniciais, voz e volume padrão ainda não definidos.
Estado: requisito registrado; implementação futura.

## Armário — apelidos, voz e configuração corporal
Cada aparência de avatar poderá armazenar apelido próprio, apresentação visual (feminina, masculina, andrógina ou outra), voz e atributos corporais modificáveis. Predefinições oficiais opcionais fornecidas pelo usuário: avatar adulto Ana, voz feminina, seios e glúteos grandes; avatar adulto Arthur, voz masculina e corpo musculoso. Prever controles de estatura, proporções, volume de seios e glúteos, musculatura, silhueta, rosto, cabelo, vestuário e acessórios, conforme o formato do avatar. Atributos independentes, sem impor uma aparência a determinada voz ou apelido. Permitir salvar, editar, selecionar e restaurar aparências com pré-visualização; manter os dados localmente. Apelido é apenas identificação da apresentação visual, não substitui NEXUS; cor identitária roxa e olhos roxos permanecem imutáveis (#23). A seleção de voz usa os contratos da #25. O padrão de fábrica é NEXUS, não humano; o mecanismo de renderização e a arte final ainda não foram definidos. Requisito documental; implementação e testes pendentes.

## Predefinições do Armário — decisão aprovada
- NEXUS (padrão de fábrica): círculo espectral roxo, não humano, semelhante à assinatura circular do nome e da logo; sem anatomia humana. Opção de restaurar padrão sempre disponível.
- Ana: predefinição feminina adulta opcional, voz feminina, seios e glúteos grandes, olhos roxos; atributos editáveis exceto invariantes de identidade.
- Arthur: predefinição masculina adulta opcional, voz masculina, corpo musculoso, olhos roxos; atributos editáveis exceto invariantes de identidade.
As predefinições são aparências selecionáveis da mesma inteligência. O padrão espectral não precisa de olhos figurativos. Não definir arte final, tecnologia de renderização ou voz padrão do NEXUS sem decisão posterior.

## Armário local

Em **Configurações → Avatar do NEXUS**, a forma e o apelido mudam
primeiro na prévia. **Aplicar aparência** atualiza a preferência ativa.
O Armário guarda até 20 combinações nomeadas no WebView e permite
reabrir, editar e remover uma combinação. Restaurar o avatar espectral
troca a aparência ativa e conserva as combinações salvas. O recorte usa
as formas existentes e mantém o roxo como parte da identidade.
Renderização corporal e isolamento entre perfis seguem pendentes.
A aparência pode definir uma voz eSpeak NG independente da forma e do
apelido. Ao aplicar a aparência, o chat usa essa voz na prévia e no
aviso de conclusão quando habilitado. Se o sintetizador estiver
indisponível, a interface sinaliza a indisponibilidade. A opção de usar
a preferência de voz do chat mantém a configuração anterior.

Em **Configurações → Aparência**, desmarcar **Animações do aplicativo**
desativa movimentos e transições da interface. A escolha fica salva no
WebView. Com a opção marcada, ainda vale a preferência de movimento
reduzido do sistema. O chat também mantém seu controle específico.

**Perfil do Armário** permite alternar entre o perfil Padrão e até oito
perfis locais nomeados. Cada perfil tem aparência ativa, Armário e
preferências de voz próprios. O perfil Padrão usa as chaves anteriores
do WebView, preservando as escolhas já salvas. Esse isolamento organiza
preferências no mesmo dispositivo. Conversas, memórias, permissões e
dados do backend continuam compartilhados neste recorte.
