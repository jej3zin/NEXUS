# Evidências de licenças por versão — R10

**Data:** 01/01/2027. **Estado:** conferência preliminar de declarações externas, não verificação jurídica ou auditoria de artefato. Base: `1d1386061fc8b11f6aa5bfb289b57b8658dacf93`. Complementa, sem sobrescrever, o [inventário R9](dependency-inventory-r9.md) e seu [registro integral](dependency-register-r9.md).

## Método e limites

Foram confrontados os nomes e versões fixados nos locks R9 com metadados públicos do PyPI, documentação de crates versionada no Docs.rs e respostas de registros públicos quando disponíveis. Todas as fontes abaixo identificam a versão pesquisada. As declarações foram registradas de forma concisa; não se presume que elas cubram cada arquivo, componente integrado, licença secundária, asset ou dependência transitiva. Não foram baixados, instalados ou executados pacotes. Em dois casos, somente a igualdade de metadados de hash foi conferida, não o hash dos bytes do artefato.

## Resultado cumulativo

| Ecossistema | Entradas externas R9 | Declaração no lock | Conferência externa de declaração R10 | Sem declaração localizada (R9 + R10) |
| --- | ---: | ---: | ---: | ---: |
| Python | 39 | 0 | 39 | 0 |
| JavaScript | 113 | 113 | 1 | 0 |
| Rust | 436 | 0 | 19 | 417 |
| Total | 588 | 113 | 59 | 417 |

As 59 consultas não se somam integralmente às 113 declarações anteriores: uma delas confirma a declaração npm de React. Assim, 171/588 entradas têm ao menos uma declaração localizada. Destas, 112 do npm ainda não foram corroboradas externamente. Nenhuma das 588 foi validada pela inspeção de todos os textos e bytes do pacote de distribuição nesta rodada. Três declarações Rust do ecossistema Tauri exigem discriminação por componente; outras declarações textuais não são tratadas como expressões SPDX concluídas.

### Python — todas as 39 entradas externas

| Pacote | Versão | Declaração observada | Tipo e fonte |
| --- | --- | --- | --- |
| `annotated-doc` | 0.0.7 | MIT | [License expression](https://pypi.org/project/annotated-doc/0.0.7/) |
| `annotated-types` | 0.8.0 | MIT | [License expression](https://pypi.org/project/annotated-types/0.8.0/) |
| `anyio` | 4.16.0 | MIT | [License expression](https://pypi.org/project/anyio/4.16.0/) |
| `attrs` | 26.1.0 | MIT | [License expression](https://pypi.org/project/attrs/26.1.0/) |
| `certifi` | 2026.11.20 | MPL-2.0 | [License / declaração textual](https://pypi.org/project/certifi/2026.11.20/) |
| `cffi` | 2.1.1 | MIT-0 | [License expression](https://pypi.org/project/cffi/2.1.1/) |
| `click` | 8.5.1 | BSD-3-Clause | [License expression](https://pypi.org/project/click/8.5.1/) |
| `colorama` | 0.4.6 | BSD-3-Clause | [License / declaração textual](https://pypi.org/project/colorama/0.4.6/) |
| `cryptography` | 50.0.2 | Apache-2.0 OR BSD-3-Clause | [License expression](https://pypi.org/project/cryptography/50.0.2/) |
| `fastapi` | 0.165.0 | MIT | [License expression](https://pypi.org/project/fastapi/0.165.0/) |
| `h11` | 0.16.0 | MIT | [License / declaração textual](https://pypi.org/project/h11/0.16.0/) |
| `httpcore` | 1.0.9 | BSD-3-Clause | [License expression](https://pypi.org/project/httpcore/1.0.9/) |
| `httpx` | 0.29.0 | BSD-3-Clause | [License expression](https://pypi.org/project/httpx/0.29.0/) |
| `httpx-sse` | 0.4.3 | MIT | [License / declaração textual](https://pypi.org/project/httpx-sse/0.4.3/) |
| `idna` | 3.20 | BSD-3-Clause | [License expression](https://pypi.org/project/idna/3.20/) |
| `iniconfig` | 2.3.1 | MIT | [License expression](https://pypi.org/project/iniconfig/2.3.1/) |
| `jsonschema` | 4.26.0 | MIT | [License expression](https://pypi.org/project/jsonschema/4.26.0/) |
| `jsonschema-specifications` | 2025.9.1 | MIT | [License expression](https://pypi.org/project/jsonschema-specifications/2025.9.1/) |
| `mcp` | 1.26.0 | MIT | [License / declaração textual](https://pypi.org/project/mcp/1.26.0/) |
| `opentelemetry-api` | 1.45.2 | Apache-2.0 | [License expression](https://pypi.org/project/opentelemetry-api/1.45.2/) |
| `packaging` | 26.4 | Apache-2.0 OR BSD-2-Clause | [License expression](https://pypi.org/project/packaging/26.4/) |
| `pluggy` | 1.7.0 | MIT | [License / declaração textual](https://pypi.org/project/pluggy/1.7.0/) |
| `pycparser` | 3.12 | BSD-3-Clause | [License expression](https://pypi.org/project/pycparser/3.12/) |
| `pydantic` | 2.14.4 | MIT | [License expression](https://pypi.org/project/pydantic/2.14.4/) |
| `pydantic-core` | 2.50.5 | MIT | [License expression](https://pypi.org/project/pydantic-core/2.50.5/) |
| `pydantic-settings` | 2.16.3 | MIT | [License expression](https://pypi.org/project/pydantic-settings/2.16.3/) |
| `pygments` | 2.21.0 | BSD-2-Clause | [License expression](https://pypi.org/project/pygments/2.21.0/) |
| `pyjwt` | 2.15.1 | MIT | [License expression](https://pypi.org/project/pyjwt/2.15.1/) |
| `pytest` | 9.2.0 | MIT | [License expression](https://pypi.org/project/pytest/9.2.0/) |
| `python-dotenv` | 1.2.4 | BSD-3-Clause | [License / declaração textual](https://pypi.org/project/python-dotenv/1.2.4/) |
| `python-multipart` | 0.0.34 | Apache-2.0 | [License expression](https://pypi.org/project/python-multipart/0.0.34/) |
| `pywin32` | 312 | Python Software Foundation License (PSF; versão não especificada) | [License / declaração textual](https://pypi.org/project/pywin32/312/) |
| `referencing` | 0.37.0 | MIT | [License expression](https://pypi.org/project/referencing/0.37.0/) |
| `rpds-py` | 2026.9.1 | MIT | [License expression](https://pypi.org/project/rpds-py/2026.9.1/) |
| `sse-starlette` | 3.7.1 | BSD-3-Clause | [License expression](https://pypi.org/project/sse-starlette/3.7.1/) |
| `starlette` | 1.10.0 | BSD-3-Clause | [License expression](https://pypi.org/project/starlette/1.10.0/) |
| `typing-extensions` | 4.16.0 | PSF-2.0 | [License expression](https://pypi.org/project/typing-extensions/4.16.0/) |
| `typing-inspection` | 0.4.5 | MIT | [License expression](https://pypi.org/project/typing-inspection/0.4.5/) |
| `uvicorn` | 0.55.0 | BSD-3-Clause | [License expression](https://pypi.org/project/uvicorn/0.55.0/) |

### Rust — 19 entradas com declaração localizada

| Crate | Versão | Declaração observada | Tipo e fonte |
| --- | --- | --- | --- |
| `gdk-sys` | 0.18.2 | MIT | [manifesto](https://docs.rs/crate/gdk-sys/0.18.2/source/Cargo.toml) |
| `gdkx11-sys` | 0.18.2 | MIT | [manifesto](https://docs.rs/crate/gdkx11-sys/0.18.2/source/Cargo.toml) |
| `reqwest` | 0.12.28 | MIT OR Apache-2.0 | [manifesto](https://docs.rs/crate/reqwest/0.12.28/source/Cargo.toml) |
| `webkit2gtk` | 2.0.2 | MIT | [manifesto](https://docs.rs/crate/webkit2gtk/2.0.2/source/Cargo.toml) |
| `webkit2gtk-sys` | 2.0.2 | MIT | [manifesto](https://docs.rs/crate/webkit2gtk-sys/2.0.2/source/Cargo.toml) |
| `cairo-rs` | 0.18.5 | MIT | [README](https://docs.rs/crate/cairo-rs/0.18.5) |
| `gdk-pixbuf` | 0.18.5 | MIT | [README](https://docs.rs/crate/gdk-pixbuf/0.18.5) |
| `gio` | 0.18.4 | MIT | [README](https://docs.rs/crate/gio/0.18.4) |
| `glib` | 0.18.5 | MIT | [README](https://docs.rs/crate/glib/0.18.5) |
| `gtk` | 0.18.2 | MIT | [README](https://docs.rs/crate/gtk/0.18.2) |
| `javascriptcore-rs` | 1.1.2 | MIT | [README](https://docs.rs/crate/javascriptcore-rs/1.1.2) |
| `libc` | 0.2.191 | Apache-2.0 OR MIT | [README](https://docs.rs/crate/libc/0.2.191) |
| `reqwest` | 0.13.5 | Apache-2.0 OR MIT | [README](https://docs.rs/crate/reqwest/0.13.5) |
| `serde_json` | 1.0.154 | MIT OR Apache-2.0 | [API](https://crates.io/api/v1/crates/serde_json/1.0.154) |
| `tokio` | 1.54.1 | MIT | [README](https://docs.rs/crate/tokio/1.54.1) |
| `wry` | 0.57.4 | Apache-2.0/MIT (declaração textual) | [README](https://docs.rs/crate/wry/0.57.4) |
| `tauri` | 2.12.7 | MIT ou MIT/Apache 2.0 conforme componente; logo CC-BY-NC-ND | [README](https://docs.rs/crate/tauri/2.12.7) |
| `tauri-build` | 2.7.6 | MIT ou MIT/Apache 2.0 conforme componente; logo CC-BY-NC-ND | [README](https://docs.rs/crate/tauri-build/2.7.6) |
| `tauri-runtime-wry` | 2.12.5 | MIT ou MIT/Apache 2.0 conforme componente; logo CC-BY-NC-ND | [README](https://docs.rs/crate/tauri-runtime-wry/2.12.5) |

O checksum de `serde_json@1.0.154` no Cargo.lock coincide com aquele exibido pela API crates.io: `e7e9cc8b1b85264074fbcc02a88680c4096b1e47df8f739dceb03bf482f04bd6`. O pacote não foi baixado ou inspecionado.

### JavaScript — confirmação adicional

| Pacote | Versão | Lock | Fonte externa | Resultado |
| --- | --- | --- | --- | --- |
| `react` | 19.3.1 | MIT | [Registro npm](https://registry.npmjs.org/react/19.3.1) | MIT e campo dist.integrity coincidem com lock |

O valor SHA-512 declarado por ambas as fontes é `sha512-QNhWdt7nrgVWWQG58QuGsAR3jv3Hbe4mb4vz7w2csnHavciZJgda1CPNaldF6eVxv90ud3jUXpKlHL69gO38yw==`. Isso não valida os bytes baixados.

### Consultas prioritárias não conclusivas

Das 42 entradas Rust selecionadas para consulta (dependências diretas, bibliotecas de interface/nativas e versões próximas), 19 tiveram declaração localizada, 23 não tiveram confirmação suficiente. As demais 394 entradas Rust não foram consultadas nesta rodada. As 23 pendentes, identificadas por versão no lock, são:

- `cairo-sys-rs@0.18.2`
- `gdk@0.18.2`
- `gdk-pixbuf-sys@0.18.0`
- `gdkwayland-sys@0.18.2`
- `gdkx11@0.18.2`
- `gio-sys@0.18.1`
- `glib-macros@0.18.5`
- `glib-sys@0.18.1`
- `gtk-sys@0.18.2`
- `gtk3-macros@0.18.2`
- `javascriptcore-rs-sys@1.1.1`
- `pango@0.18.3`
- `pango-sys@0.18.0`
- `soup3@0.5.0`
- `soup3-sys@0.5.0`
- `system-deps@6.2.2`
- `tao@0.37.3`
- `tao-macros@0.1.4`
- `tauri-codegen@2.7.6`
- `tauri-macros@2.7.6`
- `tauri-runtime@2.12.4`
- `tauri-utils@2.10.4`
- `tauri-winres@0.3.7`

Nove das dez dependências npm diretas/de desenvolvimento pesquisadas não tiveram confirmação externa suficiente: 
- `@tauri-apps/api@2.12.5`
- `@tauri-apps/cli@2.13.0`
- `@types/react@19.3.3`
- `@types/react-dom@19.3.0`
- `lucide-react@0.468.0`
- `react-dom@19.3.1`
- `typescript@5.9.3`
- `vite@6.4.6`
- `vitest@4.1.12`

Alguns endpoints de metadados, páginas de manifesto ou páginas de versão estavam indisponíveis via consulta pública; outras apresentaram texto insuficiente. Isso não demonstra ausência de publicação, licença ou problema de segurança. Nenhuma versão vizinha foi usada para preencher uma lacuna.

## Pontos de atenção da distribuição

- `certifi@2026.11.20` declara MPL-2.0; manter o texto aplicável, atribuições e verificar os componentes cobertos efetivamente distribuídos. [Fonte](https://pypi.org/project/certifi/2026.11.20/).
- As páginas Tauri consultadas distinguem código de logotipo. Não confundir essas condições com a licença do próprio NEXUS, nem incluir o logotipo de terceiros em uma licença geral. Verificar conteúdo dos pacotes e política de marca. [Fonte Tauri](https://docs.rs/crate/tauri/2.12.7).
- `pywin32@312` declara PSF sem versão explícita na página pesquisada; não concluir PSF-2.0. O lock inclui alvos condicionais; não presumir que o pacote integra o artefato Linux. [Fonte](https://pypi.org/project/pywin32/312/).
- Bibliotecas Rust que fazem bindings de componentes nativos não definem por si só a licença do WebKitGTK, GTK, GLib ou demais bibliotecas do sistema. Levantar as versões realmente incorporadas ou requerida(s) em cada formato de distribuição e avaliar termos próprios.
- O inventário não determina a compatibilidade do conjunto com MPL-2.0, AGPL-3.0 ou Apache-2.0, e não altera a proposta R8. Revisão de combinação e modalidade de distribuição, incluindo os textos e avisos efetivamente entregues, é requisito prévio a eventual publicação.

## Gate seguinte

1. Consultar 417 declarações Rust ainda não localizadas e corroborar as 112 declarações npm restantes.
2. Resolver declarações textuais/ambíguas, licenças por arquivo, avisos e exceções; confrontar metadados com os bytes dos artefatos fixados.
3. Gerar SBOM por artefato e alvo aprovado, não apenas por existência no lock; manter origem, tipo de dependência, texto de licença, digest e relação com distribuição.
4. Avaliar bibliotecas de sistema, mídia, modelos, proveniência e titularidade antes de conferir compatibilidade e submeter a revisão competente.
5. Obter decisão expressa do fundador em [deliberação R8](ratification-r8.md). Não criar LICENSE, metadado de licença ou direito de distribuição nesta etapa.

R10 não executa CI, não altera runtime, não homologa independência e não interfere nos ensaios. Guardian, PQD-001 e Constituição vigente permanecem preservados.
