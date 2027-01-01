# Evidências de licenças por versão — R11

**Data:** 01/01/2027. **Estado:** segunda rodada de conferência externa de declarações, não auditoria de artefato nem aprovação de distribuição. Base: `c432b592aca4196fbf5877261d74746a7e9e96a0`. Preservar os [registros R9](dependency-register-r9.md) e [R10](license-evidence-r10.md) como evidências históricas.

## Escopo e resultados

Foram tentadas consultas por versão às 417 entradas Rust ainda sem declaração localizada na R10. Para as primeiras 60, pesquisaram-se manifestos publicados no Docs.rs, com segunda tentativa de README para os 53 não resolvidos. Para as outras 357, pesquisou-se a declaração de licença no README versionado. Das 112 entradas npm ainda sem corroboração externa, todas receberam tentativa pelo endpoint versionado do registro npm; nove diretas/de desenvolvimento também receberam tentativa pelo CDN jsDelivr. Nenhum pacote foi instalado ou executado. As fontes com erro, resultado insuficiente, informação sobre outro componente ou expressão incompleta sem declaração discernível permanecem pendentes.

| Ecossistema | Entradas | Declarações R9/R10 | Novas R11 | Total com declaração | Sem declaração localizada |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 39 | 39 | 0 | 39 | 0 |
| npm | 113 | 113 | 0 (1 corroborada) | 113 | 0 |
| Rust | 436 | 19 | 106 | 125 | 311 |
| **Total** | **588** | **171** | **106** | **277** | **311** |

Há 166 entradas cuja declaração foi observada em fonte externa da versão ao longo de R10–R11. 111 entradas npm ainda só possuem a declaração do lock. Os números contabilizam declarações observadas, não licenças juridicamente concluídas. Nenhuma declaração foi inferida de versão vizinha ou de um nome semelhante.

## Rust — novas declarações (106)

A expressão é registrada quando explícita; descrições textuais são preservadas como tal, e exigem confirmação nos textos dos pacotes. Não se presume que a licença do repositório cubra todos os subcomponentes ou que todos os alvos do lock sejam distribuídos.

| Crate | Versão | Declaração observada | Fonte |
| --- | --- | --- | --- |
| `adler2` | 2.0.1 | 0BSD | [README versionado](https://docs.rs/crate/adler2/2.0.1) |
| `aho-corasick` | 1.1.5 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/aho-corasick/1.1.5) |
| `atomic-waker` | 1.1.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/atomic-waker/1.1.2) |
| `base64` | 0.21.7 | MIT e Apache-2.0 (dupla licença; verificar expressão exata) | [README versionado](https://docs.rs/crate/base64/0.21.7) |
| `base64` | 0.22.1 | MIT OR Apache-2.0 | [manifesto versionado](https://docs.rs/crate/base64/0.22.1/source/Cargo.toml) |
| `base64` | 0.23.1 | MIT e Apache-2.0 (dupla licença; verificar expressão exata) | [README versionado](https://docs.rs/crate/base64/0.23.1) |
| `bit-set` | 0.11.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/bit-set/0.11.1) |
| `bit-set` | 0.8.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/bit-set/0.8.0) |
| `bit-vec` | 0.10.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/bit-vec/0.10.2) |
| `bit-vec` | 0.8.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/bit-vec/0.8.0) |
| `block2` | 0.6.2 | MIT | [manifesto versionado](https://docs.rs/crate/block2/0.6.2/source/Cargo.toml) |
| `bs58` | 0.5.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/bs58/0.5.1) |
| `byteorder` | 1.5.0 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/byteorder/1.5.0) |
| `bytes` | 1.12.2 | MIT | [README versionado](https://docs.rs/crate/bytes/1.12.2) |
| `cc` | 1.12.0 | MIT OR Apache-2.0 | [manifesto versionado](https://docs.rs/crate/cc/1.12.0/source/Cargo.toml) |
| `cfb` | 0.14.0 | MIT | [manifesto versionado](https://docs.rs/crate/cfb/0.14.0/source/Cargo.toml) |
| `cfg-expr` | 0.15.8 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/cfg-expr/0.15.8) |
| `cfg-if` | 1.0.5 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/cfg-if/1.0.5) |
| `chrono` | 0.4.45 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/chrono/0.4.45) |
| `cookie` | 0.18.3 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/cookie/0.18.3) |
| `core-foundation-sys` | 0.8.7 | MIT OR Apache-2.0 | [manifesto versionado](https://docs.rs/crate/core-foundation-sys/0.8.7/source/Cargo.toml) |
| `core-graphics` | 0.25.0 | MIT OR Apache-2.0 | [manifesto versionado](https://docs.rs/crate/core-graphics/0.25.0/source/Cargo.toml) |
| `crc32fast` | 1.5.6 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/crc32fast/1.5.6) |
| `crossbeam-channel` | 0.5.17 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/crossbeam-channel/0.5.17) |
| `crossbeam-utils` | 0.8.23 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/crossbeam-utils/0.8.23) |
| `crypto-common` | 0.1.7 | MIT OR Apache-2.0 | [manifesto versionado](https://docs.rs/crate/crypto-common/0.1.7/source/Cargo.toml) |
| `dirs` | 7.0.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/dirs/7.0.0) |
| `dlopen2` | 0.8.2 | MIT | [README versionado](https://docs.rs/crate/dlopen2/0.8.2) |
| `dlopen2_derive` | 0.4.3 | MIT | [README versionado](https://docs.rs/crate/dlopen2_derive/0.4.3) |
| `dom_query` | 0.28.0 | MIT | [README versionado](https://docs.rs/crate/dom_query/0.28.0) |
| `embed_plist` | 1.2.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/embed_plist/1.2.2) |
| `fastrand` | 2.5.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/fastrand/2.5.0) |
| `find-msvc-tools` | 0.1.16 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/find-msvc-tools/0.1.16) |
| `flate2` | 1.1.11 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/flate2/1.1.11) |
| `foreign-types` | 0.5.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/foreign-types/0.5.0) |
| `futures-core` | 0.3.34 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/futures-core/0.3.34) |
| `futures-sink` | 0.3.34 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/futures-sink/0.3.34) |
| `futures-util` | 0.3.34 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/futures-util/0.3.34) |
| `hashbrown` | 0.17.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/hashbrown/0.17.2) |
| `heck` | 0.4.1 | MIT e Apache-2.0 (dupla licença; verificar expressão exata) | [README versionado](https://docs.rs/crate/heck/0.4.1) |
| `heck` | 0.5.0 | MIT e Apache-2.0 (dupla licença; verificar expressão exata) | [README versionado](https://docs.rs/crate/heck/0.5.0) |
| `hex` | 0.4.3 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/hex/0.4.3) |
| `http` | 1.5.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/http/1.5.0) |
| `http-body-util` | 0.1.5 | MIT | [README versionado](https://docs.rs/crate/http-body-util/0.1.5) |
| `httparse` | 1.10.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/httparse/1.10.1) |
| `hyper` | 1.13.0 | MIT | [README versionado](https://docs.rs/crate/hyper/1.13.0) |
| `hyper-util` | 0.1.21 | MIT | [README versionado](https://docs.rs/crate/hyper-util/0.1.21) |
| `iana-time-zone` | 0.1.65 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/iana-time-zone/0.1.65) |
| `idna` | 1.1.0 | Código MIT OR Apache-2.0; dados de teste Unicode-3.0 | [README versionado](https://docs.rs/crate/idna/1.1.0) |
| `idna_adapter` | 1.2.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/idna_adapter/1.2.2) |
| `infer` | 0.22.0 | MIT | [README versionado](https://docs.rs/crate/infer/0.22.0) |
| `ipnet` | 2.12.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/ipnet/2.12.2) |
| `jiff` | 0.2.46 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/jiff/0.2.46) |
| `jni` | 0.21.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/jni/0.21.1) |
| `jni-sys` | 0.3.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/jni-sys/0.3.1) |
| `jni-sys` | 0.4.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/jni-sys/0.4.1) |
| `jsonptr` | 0.7.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/jsonptr/0.7.1) |
| `libdbus-sys` | 0.2.7 | Bindings MIT/Apache-2.0; libdbus GPL-2.0+ / AFL (texto; verificar versão e distribuição) | [README versionado](https://docs.rs/crate/libdbus-sys/0.2.7) |
| `memchr` | 2.8.3 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/memchr/2.8.3) |
| `num_enum` | 0.7.6 | BSD-3-Clause OR Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/num_enum/0.7.6) |
| `num-traits` | 0.2.19 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/num-traits/0.2.19) |
| `parking_lot` | 0.12.5 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/parking_lot/0.12.5) |
| `pkg-config` | 0.3.34 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/pkg-config/0.3.34) |
| `png` | 0.18.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/png/0.18.1) |
| `powerfmt` | 0.2.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/powerfmt/0.2.1) |
| `proc-macro-crate` | 3.5.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/proc-macro-crate/3.5.0) |
| `quick-xml` | 0.42.0 | MIT | [README versionado](https://docs.rs/crate/quick-xml/0.42.0) |
| `r-efi` | 5.3.0 | MIT OR Apache-2.0 OR LGPL-2.1-or-later | [README versionado](https://docs.rs/crate/r-efi/5.3.0) |
| `r-efi` | 6.0.0 | MIT OR Apache-2.0 OR LGPL-2.1-or-later | [README versionado](https://docs.rs/crate/r-efi/6.0.0) |
| `regex` | 1.13.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/regex/1.13.2) |
| `rustc_version` | 0.4.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/rustc_version/0.4.1) |
| `serde_spanned` | 0.6.9 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/serde_spanned/0.6.9) |
| `serde_spanned` | 1.1.3 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/serde_spanned/1.1.3) |
| `serde_urlencoded` | 0.7.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/serde_urlencoded/0.7.1) |
| `serde_with` | 3.25.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/serde_with/3.25.0) |
| `sha2` | 0.10.9 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/sha2/0.10.9) |
| `sha2` | 0.11.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/sha2/0.11.2) |
| `shlex` | 2.0.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/shlex/2.0.1) |
| `socket2` | 0.6.5 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/socket2/0.6.5) |
| `softbuffer` | 0.4.8 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/softbuffer/0.4.8) |
| `strsim` | 0.11.1 | MIT | [README versionado](https://docs.rs/crate/strsim/0.11.1) |
| `time` | 0.3.55 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/time/0.3.55) |
| `tokio-util` | 0.7.20 | MIT | [README versionado](https://docs.rs/crate/tokio-util/0.7.20) |
| `toml` | 0.8.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/toml/0.8.2) |
| `toml` | 1.2.3+spec-1.1.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/toml/1.2.3%2Bspec-1.1.0) |
| `toml_datetime` | 0.6.3 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/toml_datetime/0.6.3) |
| `toml_edit` | 0.19.15 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/toml_edit/0.19.15) |
| `toml_edit` | 0.20.2 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/toml_edit/0.20.2) |
| `tower` | 0.5.3 | MIT | [README versionado](https://docs.rs/crate/tower/0.5.3) |
| `tower-http` | 0.6.11 | MIT | [README versionado](https://docs.rs/crate/tower-http/0.6.11) |
| `tower-layer` | 0.3.3 | MIT | [README versionado](https://docs.rs/crate/tower-layer/0.3.3) |
| `tower-service` | 0.3.3 | MIT | [README versionado](https://docs.rs/crate/tower-service/0.3.3) |
| `tracing` | 0.1.44 | MIT | [README versionado](https://docs.rs/crate/tracing/0.1.44) |
| `tracing-core` | 0.1.36 | MIT | [README versionado](https://docs.rs/crate/tracing-core/0.1.36) |
| `typenum` | 1.20.1 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/typenum/1.20.1) |
| `unicode-ident` | 1.0.27 | Código não gerado Apache-2.0 OR MIT; dados Unicode sob licença Unicode (versão a verificar) | [README versionado](https://docs.rs/crate/unicode-ident/1.0.27) |
| `uuid` | 1.29.3 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/uuid/1.29.3) |
| `version_check` | 0.9.5 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/version_check/0.9.5) |
| `version-compare` | 0.2.1 | MIT | [README versionado](https://docs.rs/crate/version-compare/0.2.1) |
| `walkdir` | 2.5.1 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/walkdir/2.5.1) |
| `wasi` | 0.11.1+wasi-snapshot-preview1 | Apache-2.0 WITH LLVM-exception | [README versionado](https://docs.rs/crate/wasi/0.11.1%2Bwasi-snapshot-preview1) |
| `wasm-bindgen` | 0.2.130 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/wasm-bindgen/0.2.130) |
| `web-time` | 1.1.0 | Apache-2.0 OR MIT | [README versionado](https://docs.rs/crate/web-time/1.1.0) |
| `winapi-util` | 0.1.11 | MIT OR Unlicense | [README versionado](https://docs.rs/crate/winapi-util/0.1.11) |
| `wit-bindgen` | 0.57.1 | Apache-2.0 WITH LLVM-exception | [README versionado](https://docs.rs/crate/wit-bindgen/0.57.1) |
| `zmij` | 1.0.23 | MIT | [README versionado](https://docs.rs/crate/zmij/1.0.23) |

## npm — confirmação adicional

| Pacote | Versão | Lock e registro | Evidência |
| --- | --- | --- | --- |
| esbuild | 0.25.12 | MIT; campo integrity coincidente | [Registro npm](https://registry.npmjs.org/esbuild/0.25.12) |

Campo SHA-512 comum: `sha512-bbPBYYrtZbkt6Os6FiTLCTFxvq4tt3JKall1vRwshA3fdVztsLAatFaZobhkBC8/BrPetoa0oksYoKXoG4ryJg==`. Assim como as duas correspondências R10, não houve comparação com os bytes baixados. O registro de origem não prova ausência de alterações ou validade de todos os direitos.

## Achados que exigem análise por artefato

- [libdbus-sys 0.2.7](https://docs.rs/crate/libdbus-sys/0.2.7): a documentação distingue bindings de libdbus e descreve vinculação dinâmica por padrão e possibilidade de construção integrada. Antes de avaliar a distribuição, identificar as features reais e a licença exata da biblioteca nativa.
- [idna 1.1.0](https://docs.rs/crate/idna/1.1.0) e [unicode-ident 1.0.27](https://docs.rs/crate/unicode-ident/1.0.27): as declarações distinguem código e dados Unicode; verificar quais arquivos entram no produto e avisos aplicáveis.
- [r-efi 5.3.0](https://docs.rs/crate/r-efi/5.3.0) e [6.0.0](https://docs.rs/crate/r-efi/6.0.0) apresentam alternativas de licença; não confundir OR com obrigação cumulativa nem presumir que o componente de plataforma é distribuído.
- Os README de projetos que mencionam apenas o cabeçalho de licença, um artigo acadêmico ou a licença de um projeto relacionado não foram suficientes para conclusão. Exemplo: o texto de Ryu menciona licença do artigo; isso não determina a licença do código.

## Backlog completo para coleta autorizada

### Rust: 311 entradas ainda sem declaração localizada

- `alloc-no-stdlib@3.0.0`
- `alloc-stdlib@0.3.0`
- `android_system_properties@0.1.6`
- `anyhow@1.0.105`
- `atk@0.18.2`
- `atk-sys@0.18.2`
- `autocfg@1.5.1`
- `bitflags@1.3.2`
- `bitflags@2.13.2`
- `block-buffer@0.10.4`
- `block-buffer@0.12.1`
- `brotli@9.1.3`
- `brotli-decompressor@6.4.0`
- `bumpalo@3.20.4`
- `bytemuck@1.25.2`
- `cairo-sys-rs@0.18.2`
- `camino@1.2.6`
- `cargo-platform@0.1.9`
- `cargo_metadata@0.19.2`
- `cargo_toml@1.0.1`
- `cesu8@1.1.0`
- `combine@4.6.9`
- `const-oid@0.10.3`
- `core-foundation@0.10.1`
- `core-graphics-types@0.2.0`
- `cpufeatures@0.2.17`
- `cpufeatures@0.3.1`
- `crypto-common@0.2.2`
- `cssparser@0.37.0`
- `cssparser@0.38.0`
- `cssparser-macros@0.7.1`
- `ctor@1.0.14`
- `darling@0.24.1`
- `darling_core@0.24.1`
- `darling_macro@0.24.1`
- `dbus@0.9.12`
- `deranged@0.5.9`
- `derive_more@2.1.1`
- `derive_more-impl@2.1.1`
- `digest@0.10.7`
- `digest@0.11.3`
- `dirs-sys@0.5.0`
- `dispatch2@0.3.1`
- `displaydoc@0.2.7`
- `dom_query@0.30.0`
- `dpi@0.1.2`
- `dtoa@1.0.11`
- `dtoa-short@0.3.5`
- `dunce@1.0.5`
- `dyn-clone@1.0.20`
- `embed-resource@3.0.12`
- `equivalent@1.0.3`
- `erased-serde@0.4.11`
- `fdeflate@0.3.7`
- `field-offset@0.3.6`
- `fnv@1.0.7`
- `foldhash@0.2.0`
- `foreign-types-macros@0.2.4`
- `foreign-types-shared@0.3.1`
- `form_urlencoded@1.2.3`
- `futures-channel@0.3.34`
- `futures-executor@0.3.34`
- `futures-io@0.3.34`
- `futures-macro@0.3.34`
- `futures-task@0.3.34`
- `gdk@0.18.2`
- `gdk-pixbuf-sys@0.18.0`
- `gdkwayland-sys@0.18.2`
- `gdkx11@0.18.2`
- `generic-array@0.14.7`
- `getrandom@0.3.4`
- `getrandom@0.4.3`
- `gio-sys@0.18.1`
- `glib-macros@0.18.5`
- `glib-sys@0.18.1`
- `glob@0.3.4`
- `gobject-sys@0.18.0`
- `gtk-sys@0.18.2`
- `gtk3-macros@0.18.2`
- `hashbrown@0.12.3`
- `html5ever@0.39.0`
- `html5ever@0.40.1`
- `http-body@1.1.0`
- `hybrid-array@0.4.15`
- `iana-time-zone-haiku@0.1.2`
- `ico@0.6.0`
- `icu_collections@2.4.0`
- `icu_locale_core@2.4.0`
- `icu_normalizer@2.4.0`
- `icu_normalizer_data@2.4.0`
- `icu_properties@2.4.0`
- `icu_properties_data@2.4.0`
- `icu_provider@2.4.0`
- `ident_case@1.0.1`
- `indexmap@1.9.3`
- `indexmap@2.14.2`
- `itoa@1.0.19`
- `javascriptcore-rs-sys@1.1.1`
- `jiff@1.0.3`
- `jiff-core@0.1.8`
- `jiff-core@1.0.2`
- `jiff-static@0.2.46`
- `jiff-static@1.0.3`
- `jiff-tzdb@0.1.10`
- `jiff-tzdb@1.0.0`
- `jiff-tzdb-platform@0.1.3`
- `jiff-tzdb-platform@1.0.0`
- `jni-sys-macros@0.4.1`
- `js-sys@0.3.107`
- `json-patch@4.2.0`
- `keyboard-types@0.8.3`
- `libappindicator@0.9.0`
- `libappindicator-sys@0.9.0`
- `libloading@0.7.4`
- `libredox@0.1.25`
- `link-section@0.19.4`
- `litemap@0.8.3`
- `lock_api@0.4.14`
- `log@0.4.35`
- `markup5ever@0.39.0`
- `markup5ever@0.40.0`
- `memoffset@0.9.1`
- `mime@0.3.18`
- `miniz_oxide@0.8.9`
- `miniz_oxide@0.9.1`
- `mio@1.2.5`
- `muda@0.20.0`
- `ndk@0.9.0`
- `ndk-context@0.1.1`
- `ndk-sys@0.6.0+11769913`
- `new_debug_unreachable@1.0.6`
- `num-conv@0.2.2`
- `num_enum_derive@0.7.6`
- `objc2@0.6.5`
- `objc2-app-kit@0.3.2`
- `objc2-cloud-kit@0.3.2`
- `objc2-core-data@0.3.2`
- `objc2-core-foundation@0.3.2`
- `objc2-core-graphics@0.3.2`
- `objc2-core-image@0.3.2`
- `objc2-core-location@0.3.2`
- `objc2-core-text@0.3.2`
- `objc2-encode@4.1.0`
- `objc2-exception-helper@0.1.1`
- `objc2-foundation@0.3.2`
- `objc2-io-surface@0.3.2`
- `objc2-quartz-core@0.3.2`
- `objc2-ui-kit@0.3.2`
- `objc2-user-notifications@0.3.2`
- `objc2-web-kit@0.3.2`
- `once_cell@1.21.4`
- `option-ext@0.2.0`
- `pango@0.18.3`
- `pango-sys@0.18.0`
- `parking_lot_core@0.9.12`
- `percent-encoding@2.3.2`
- `phf@0.13.1`
- `phf@0.14.0`
- `phf_codegen@0.13.1`
- `phf_codegen@0.14.0`
- `phf_generator@0.13.1`
- `phf_generator@0.14.0`
- `phf_macros@0.13.1`
- `phf_macros@0.14.0`
- `phf_shared@0.13.1`
- `phf_shared@0.14.0`
- `pin-project-lite@0.2.18`
- `plist@1.10.5`
- `portable-atomic@1.15.0`
- `portable-atomic-util@0.2.8`
- `potential_utf@0.1.6`
- `precomputed-hash@0.1.1`
- `proc-macro-crate@1.3.1`
- `proc-macro-crate@2.0.2`
- `proc-macro-error@1.0.4`
- `proc-macro-error-attr@1.0.4`
- `proc-macro2@1.0.107`
- `quote@1.0.47`
- `raw-window-handle@0.6.2`
- `redox_syscall@0.5.18`
- `redox_users@0.5.3`
- `ref-cast@1.0.27`
- `ref-cast-impl@1.0.27`
- `regex-automata@0.4.19`
- `regex-syntax@0.8.12`
- `rustc-hash@2.1.3`
- `rustversion@1.0.23`
- `ryu@1.0.23`
- `same-file@1.0.6`
- `schemars@0.8.22`
- `schemars@0.9.0`
- `schemars@1.2.3`
- `schemars_derive@0.8.22`
- `scopeguard@1.2.0`
- `selectors@0.38.0`
- `selectors@0.41.0`
- `semver@1.0.28`
- `serde@1.0.229`
- `serde-untagged@0.1.9`
- `serde_core@1.0.229`
- `serde_derive@1.0.229`
- `serde_derive_internals@0.29.1`
- `serde_repr@0.1.21`
- `serde_with_macros@3.25.0`
- `serialize-to-javascript@0.1.2`
- `serialize-to-javascript-impl@0.1.2`
- `servo_arc@0.4.3`
- `servo_arc@0.5.0`
- `simd-adler32@0.3.10`
- `siphasher@1.0.4`
- `slab@0.4.12`
- `smallvec@1.16.6`
- `soup3@0.5.0`
- `soup3-sys@0.5.0`
- `stable_deref_trait@1.2.1`
- `static_vcruntime@3.0.0`
- `string_cache@0.9.0`
- `string_cache@0.11.0`
- `string_cache_codegen@0.6.1`
- `string_cache_codegen@0.11.2`
- `swift-rs@1.0.9`
- `syn@1.0.109`
- `syn@2.0.119`
- `syn@3.0.10`
- `sync_wrapper@1.0.2`
- `synstructure@0.14.0`
- `system-deps@6.2.2`
- `tao@0.37.3`
- `tao-macros@0.1.4`
- `target-lexicon@0.12.16`
- `tauri-codegen@2.7.6`
- `tauri-macros@2.7.6`
- `tauri-runtime@2.12.4`
- `tauri-utils@2.10.4`
- `tauri-winres@0.3.7`
- `tendril@0.5.1`
- `thiserror@1.0.69`
- `thiserror@2.0.21`
- `thiserror-impl@1.0.69`
- `thiserror-impl@2.0.21`
- `time-core@0.1.9`
- `time-macros@0.2.32`
- `tinystr@0.8.5`
- `tinyvec@1.13.3`
- `toml_datetime@1.1.3+spec-1.1.0`
- `toml_edit@0.25.21+spec-1.1.0`
- `toml_parser@1.1.7+spec-1.1.0`
- `toml_writer@1.2.0+spec-1.1.0`
- `tray-icon@0.25.1`
- `try-lock@0.2.5`
- `typeid@1.0.3`
- `unicode-segmentation@1.13.3`
- `url@2.5.9`
- `urlpattern@0.6.0`
- `utf8_iter@1.1.0`
- `utf_types@1.0.0`
- `vswhom@0.1.0`
- `vswhom-sys@0.1.3`
- `want@0.3.2`
- `wasip2@1.0.4+wasi-0.2.12`
- `wasm-bindgen-futures@0.4.80`
- `wasm-bindgen-macro@0.2.130`
- `wasm-bindgen-macro-support@0.2.130`
- `wasm-bindgen-shared@0.2.130`
- `wasm-streams@0.5.0`
- `web-sys@0.3.107`
- `web_atoms@0.2.6`
- `web_atoms@0.3.0`
- `webview2-com@0.39.1`
- `webview2-com-macros@0.8.1`
- `webview2-com-sys@0.39.1`
- `winapi@0.3.9`
- `winapi-i686-pc-windows-gnu@0.4.0`
- `winapi-x86_64-pc-windows-gnu@0.4.0`
- `window-vibrancy@0.8.1`
- `windows@0.62.2`
- `windows-collections@0.3.2`
- `windows-core@0.62.2`
- `windows-future@0.3.2`
- `windows-implement@0.60.2`
- `windows-interface@0.59.3`
- `windows-link@0.2.1`
- `windows-numerics@0.3.1`
- `windows-result@0.4.1`
- `windows-strings@0.5.1`
- `windows-sys@0.45.0`
- `windows-sys@0.61.2`
- `windows-targets@0.42.2`
- `windows-threading@0.2.1`
- `windows-version@0.1.7`
- `windows_aarch64_gnullvm@0.42.2`
- `windows_aarch64_msvc@0.42.2`
- `windows_i686_gnu@0.42.2`
- `windows_i686_msvc@0.42.2`
- `windows_x86_64_gnu@0.42.2`
- `windows_x86_64_gnullvm@0.42.2`
- `windows_x86_64_msvc@0.42.2`
- `winnow@0.5.40`
- `winnow@1.0.5`
- `winreg@0.56.0`
- `writeable@0.6.4`
- `x11@2.21.0`
- `x11-dl@2.21.0`
- `yoke@0.8.4`
- `yoke-derive@0.8.4`
- `zerofrom@0.1.8`
- `zerofrom-derive@0.1.8`
- `zerotrie@0.2.5`
- `zerovec@0.11.9`
- `zerovec-derive@0.11.7`
- `zlib-rs@0.6.9`

### npm: 111 entradas com declaração do lock ainda sem corroboração externa

- `@esbuild/aix-ppc64@0.25.12`
- `@esbuild/android-arm@0.25.12`
- `@esbuild/android-arm64@0.25.12`
- `@esbuild/android-x64@0.25.12`
- `@esbuild/darwin-arm64@0.25.12`
- `@esbuild/darwin-x64@0.25.12`
- `@esbuild/freebsd-arm64@0.25.12`
- `@esbuild/freebsd-x64@0.25.12`
- `@esbuild/linux-arm@0.25.12`
- `@esbuild/linux-arm64@0.25.12`
- `@esbuild/linux-ia32@0.25.12`
- `@esbuild/linux-loong64@0.25.12`
- `@esbuild/linux-mips64el@0.25.12`
- `@esbuild/linux-ppc64@0.25.12`
- `@esbuild/linux-riscv64@0.25.12`
- `@esbuild/linux-s390x@0.25.12`
- `@esbuild/linux-x64@0.25.12`
- `@esbuild/netbsd-arm64@0.25.12`
- `@esbuild/netbsd-x64@0.25.12`
- `@esbuild/openbsd-arm64@0.25.12`
- `@esbuild/openbsd-x64@0.25.12`
- `@esbuild/openharmony-arm64@0.25.12`
- `@esbuild/sunos-x64@0.25.12`
- `@esbuild/win32-arm64@0.25.12`
- `@esbuild/win32-ia32@0.25.12`
- `@esbuild/win32-x64@0.25.12`
- `@jridgewell/sourcemap-codec@1.6.0`
- `@rollup/rollup-android-arm-eabi@4.68.9`
- `@rollup/rollup-android-arm64@4.68.9`
- `@rollup/rollup-android-x64@4.68.9`
- `@rollup/rollup-darwin-arm64@4.68.9`
- `@rollup/rollup-darwin-x64@4.68.9`
- `@rollup/rollup-freebsd-arm64@4.68.9`
- `@rollup/rollup-freebsd-x64@4.68.9`
- `@rollup/rollup-linux-arm-gnueabihf@4.68.9`
- `@rollup/rollup-linux-arm-musleabihf@4.68.9`
- `@rollup/rollup-linux-arm64-gnu@4.68.9`
- `@rollup/rollup-linux-arm64-musl@4.68.9`
- `@rollup/rollup-linux-loong64-gnu@4.68.9`
- `@rollup/rollup-linux-loong64-musl@4.68.9`
- `@rollup/rollup-linux-ppc64-gnu@4.68.9`
- `@rollup/rollup-linux-ppc64-musl@4.68.9`
- `@rollup/rollup-linux-riscv64-gnu@4.68.9`
- `@rollup/rollup-linux-riscv64-musl@4.68.9`
- `@rollup/rollup-linux-s390x-gnu@4.68.9`
- `@rollup/rollup-linux-x64-gnu@4.68.9`
- `@rollup/rollup-linux-x64-musl@4.68.9`
- `@rollup/rollup-openbsd-x64@4.68.9`
- `@rollup/rollup-openharmony-arm64@4.68.9`
- `@rollup/rollup-win32-arm64-msvc@4.68.9`
- `@rollup/rollup-win32-ia32-msvc@4.68.9`
- `@rollup/rollup-win32-x64-gnu@4.68.9`
- `@rollup/rollup-win32-x64-msvc@4.68.9`
- `@standard-schema/spec@1.1.0`
- `@tauri-apps/api@2.12.5`
- `@tauri-apps/cli@2.13.0`
- `@tauri-apps/cli-darwin-arm64@2.13.0`
- `@tauri-apps/cli-darwin-x64@2.13.0`
- `@tauri-apps/cli-linux-arm-gnueabihf@2.13.0`
- `@tauri-apps/cli-linux-arm64-gnu@2.13.0`
- `@tauri-apps/cli-linux-arm64-musl@2.13.0`
- `@tauri-apps/cli-linux-riscv64-gnu@2.13.0`
- `@tauri-apps/cli-linux-x64-gnu@2.13.0`
- `@tauri-apps/cli-linux-x64-musl@2.13.0`
- `@tauri-apps/cli-win32-arm64-msvc@2.13.0`
- `@tauri-apps/cli-win32-ia32-msvc@2.13.0`
- `@tauri-apps/cli-win32-x64-msvc@2.13.0`
- `@types/chai@5.2.3`
- `@types/deep-eql@4.0.2`
- `@types/estree@1.0.11`
- `@types/react@19.3.3`
- `@types/react-dom@19.3.0`
- `@vitest/expect@4.1.12`
- `@vitest/mocker@4.1.12`
- `@vitest/pretty-format@4.1.12`
- `@vitest/runner@4.1.12`
- `@vitest/snapshot@4.1.12`
- `@vitest/spy@4.1.12`
- `@vitest/utils@4.1.12`
- `assertion-error@2.0.1`
- `chai@6.3.0`
- `convert-source-map@2.0.0`
- `csstype@3.2.4`
- `es-module-lexer@2.3.2`
- `estree-walker@3.0.3`
- `expect-type@1.4.0`
- `fdir@6.5.0`
- `fsevents@2.3.3`
- `lucide-react@0.468.0`
- `magic-string@0.30.21`
- `nanoid@3.3.20`
- `obug@2.2.1`
- `pathe@2.0.3`
- `picocolors@1.1.1`
- `picomatch@4.0.7`
- `postcss@8.5.34`
- `react-dom@19.3.1`
- `rollup@4.68.9`
- `scheduler@0.28.0`
- `siginfo@2.0.0`
- `source-map-js@1.2.4`
- `stackback@0.0.2`
- `std-env@4.3.0`
- `tinybench@2.9.0`
- `tinyexec@1.4.0`
- `tinyglobby@0.2.17`
- `tinyrainbow@3.2.0`
- `typescript@5.9.3`
- `vite@6.4.6`
- `vitest@4.1.12`
- `why-is-node-running@2.3.0`

## Encaminhamento

O [procedimento de preparação de SBOM por artefato](sbom-preparation-r11.md) orienta uma futura coleta em ambiente autorizado, usando os próprios manifestos e textos dos pacotes em cache, sem depender exclusivamente da indexação web. A etapa requer ambiente e artefatos exatos; não realizar instalação ou coleta no sistema ativo. As lacunas permanecem abertas. Nenhuma licença concedida, aprovação jurídica, release, merge, deploy ou execução de ensaios nesta rodada.
