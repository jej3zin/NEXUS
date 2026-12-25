# V1.2.4 R5a — Offline BitTorrent v1 qualification

PR #148, parent 7615e44626fa47edf0ec0140e8dfb4d95a3ce2bd. Development branch feature/v1.2.4-content-acquisition.

## Tested scope

The trusted controller supplies an unnamed AF_UNIX socket pair and a synthetic active job. The adapter opens no listener or Internet socket. It borrows the endpoint for one exchange. The controller closes both ends. An independent Guardian permission, private worker lease, epoch checks, deadline, cancellation and queue bindings gate the result. No grants, START, endpoint, storage write or quarantine release were added.

The deliberately narrow BEP 3 profile parses a canonical info-only fixture envelope. It rejects trackers, web seeds, extension fields, unsafe names, duplicate paths and file/directory conflicts. It supports single and multiple files, with pieces spanning file boundaries. SHA-1 is used for protocol compatibility. The queue binds the exact metainfo and an independently supplied SHA-256 of the whole payload. The adapter verifies each piece, the whole artifact and computes file digests in memory. Only complete verified prefix pieces can be reused. The caller must supply those bytes. No on-disk resume is claimed.

The test peer sends a fixed handshake and unchoke followed by one requested block at a time. The client sends handshake, interested and request frames only. Unexpected messages abort the exchange. Limits are 32 KiB metadata, 64 files, eight path components, 1 MiB payload, 16 KiB blocks and a 1–30 second deadline. No general peer interoperability, v2, magnet links, discovery, seeding or live downloads.

## Engine decision

Neither Python environment exposed libtorrent and qbittorrent-nox was absent. No dependencies were installed. For subsequent evaluation, libtorrent offers per-torrent disable_dht, disable_lsd and disable_pex flags. A dedicated isolated session would still require proof of no unintended outbound traffic or upload. A qBittorrent service would require dedicated process ownership, private state and equivalent traffic tests. No production engine was selected. Never connect this test adapter to a relay or production peer.

References
- https://www.bittorrent.org/beps/bep_0003.html
- https://www.libtorrent.org/reference-Core.html

## Evidence and remaining work

Python 3.12.16 passed 68 acquisition tests including 16 new ones and 69 scanner/quarantine tests. Python 3.13.5 passed the same 68 acquisition tests. Compileall succeeded. Tests used synthetic content, real Unix sockets, SQLite and Guardian. No external peer or physical volume participated. Full pytest, CI at this revision, operator qualification and engine selection remain pending. Next integration work must bind durable source and storage receipts to the same worker session before external enablement. Rollback consists of reverting this isolated addition on the development branch. There is no schema change.
