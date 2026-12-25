#!/usr/bin/env bash
set -u
echo "=== NEXUS R4.22 SCANNER ENVIRONMENT ==="
uname -sr
for bin in systemd-run systemctl clamscan bwrap; do
    if command -v "$bin" >/dev/null; then
        printf '%s: %s\n' "$bin" "$(command -v "$bin")"
    else
        printf '%s: MISSING\n' "$bin"
    fi
done
systemd-run --version | head -n 1
if command -v clamscan >/dev/null; then
    clamscan --version
fi
echo "=== USER SERVICE MANAGER ==="
systemctl --user show -p Version -p ControlGroup
echo "=== NAMESPACE SETTINGS ==="
for p in /proc/sys/user/max_user_namespaces /proc/sys/kernel/unprivileged_userns_clone; do
    if [ -r "$p" ]; then printf '%s: ' "$p"; cat "$p"; fi
done
echo "=== CGROUP CONTROLLERS ==="
cat /sys/fs/cgroup/cgroup.controllers 2>/dev/null || true
echo "=== PROBE COMPLETE (not sandbox attestation) ==="
