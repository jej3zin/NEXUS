# Primeiros passos

## Requisitos

A Foundation tem orientação local para Linux. O desenvolvimento utiliza Python 3.12+, uv, Node.js 22, npm, Rust/Cargo e bibliotecas do Tauri 2. O chat utiliza Ollama com um modelo instalado localmente. Hardware e memória exigidos dependem do modelo e do cenário de uso; não se publica aqui requisito mínimo não homologado.

## Instalação e execução

Siga os [comandos do README](../../README.md), o [backend](../../apps/backend/README.md) e o [desktop](../../apps/desktop/README.md). Mantenha a API em loopback. Use o [guia de instalação e recuperação](../guides/mvp-installation-recovery.md) para backup e rollback; instalações gerenciadas têm procedimentos próprios.

## Uso responsável

Verifique o modelo disponível, as permissões, os recursos e a revisão utilizada. Revogue autorizações quando não forem necessárias. Não compartilhe tokens ou o banco privado. Valide alterações em ambiente isolado antes de atualizar a instalação ativa.

Se houver falha, preserve logs e o SHA para diagnóstico. Não confunda a presença de uma PR ou aprovação de CI com homologação física do Launcher.
