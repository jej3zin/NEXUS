# NEXUS Desktop (Linux)

The desktop shell uses Tauri 2 and reuses the existing React + TypeScript + Vite interface.

## Prerequisites on EndeavourOS / Arch Linux

Install the native build dependencies:

```bash
sudo pacman -S --needed base-devel curl wget file openssl webkit2gtk-4.1 appmenu-gtk-module libappindicator-gtk3 librsvg patchelf
```

Install Rust with rustup if it is not already installed, then install the Tauri CLI:

```bash
rustup default stable
cargo install tauri-cli --version "^2"
```

## Run the desktop application

```bash
cd ~/NEXUS/app/frontend
npm install
npm run tauri:dev
```

For a distributable build:

```bash
npm run tauri:build
```

Tauri outputs Linux bundles under `src-tauri/target/release/bundle/`.

## Backend

The desktop app connects to the existing local FastAPI backend at `http://127.0.0.1:8000`. The user-level `nexus-backend.service` remains responsible for starting that backend at login. The desktop shell does not execute shell commands or start/stop system services.

The Vite development server binds only to `127.0.0.1`. The Tauri Content Security Policy permits the local API and the local Vite development websocket only.
