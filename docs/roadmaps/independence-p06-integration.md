# P06 — Candidata de integração

Base f22ff27e81def5618ca5b9a7497e82228ead199c. Árvore de teste cumulativa, sem merge ou instalação. As revisões de origem foram conferidas por caminho e blob. Não integrar as PRs cumulativas em sequência como entregas independentes.

- P01 #157 220ac43353d394e53eedadb765318e9f9e54bbc4 (17 caminhos)
- P02 #158 4305c64aaaf87a13262804721fd5295e4a08c276 (5 caminhos)
- P03 #159 79230928ca4e75bd157c6ed5c6d4dfd2f14ce56d (5 caminhos)
- P04 #160 b3e180d201e3c31b9d37094c1f83d667b210b9ae (7 caminhos)
- P05 #161 2454d587b03d8836c83c15fc6d72ce2aeca02282 (11 caminhos)

Os 45 caminhos de origem são distintos. O painel de recursos e a função de telemetria com seu teste integram CPU e RAM efetivas ao simulador local. Para demandas em CPUs inteiras, a fração é arredondada para baixo. Campos explicitamente desconhecidos não recebem o valor do host. Amostras antigas mantêm compatibilidade.

Validação local Node 24, 8 cenários com placementCapacity e planPlacement reais e amostras sintéticas, incluindo quota fracionária, margem insuficiente, valores inválidos e limite exato. CI integral e homologação cruzada pendentes. A árvore reúne os candidatos, sem comprovar todos os fluxos de ponta a ponta. Conferir revogação, recuperação, limites e aprendizado em perfil descartável após CI. Rollback por abandono da candidata.
