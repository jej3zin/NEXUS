# Independent maintenance service — deployment contract

**Draft, source inspection only.** This is an administrator-reviewed deployment
template, not an installer. Do not enable from an unreviewed candidate checkout.
The app and its agents cannot install or change the trusted service.

## Provisioning prerequisites

- A distinct non-root account named `nexus-maintenance` and a dedicated client
  group named `nexus-maintenance-client`. The maintenance account uses that
  group for the socket; the authorized application account needs group access.
  Socket peer credentials still restrict requests to the configured application
  UID. Do not share maintenance credentials with the application.
- Independently reviewed runtime under root-owned, non-group/world-writable
  `/opt/nexus-maintenance`: install the supplied launch.py there and the reviewed
  backend's nexus package under backend/nexus. Never point Python at the live
  user-writable checkout. Python 3.12+ is required.
- Root-owned configuration at `/etc/nexus-maintenance/startup.json` under
  protected ancestors, readable by the maintenance identity and not writable by
  it. No secrets should be included. The required JSON keys are enabled (true),
  application_uid, maintenance_uid, storage (exactly
  /var/lib/nexus-maintenance), source (canonical absolute directory readable by
  the service), revision (full lowercase digest), manifest (nonempty mapping of
  Foundation-relative paths to expected SHA-256 hashes). The manifest and
  revision must be independently verified; do not generate expected hashes from
  untrusted modified sources and call that validation.
- The unit deliberately hides home directories. The reviewed source must be
  available outside home through an independently arranged read-only view.
  This is not evidence that a live installation matches that view.

## Activation and limits

An administrator must review the actual package, identities, config and local
systemd compatibility before installing the unit under /etc/systemd/system.
The unit creates private state and runtime directories. The daemon initializes
missing private database files as the service user, never truncates existing
ones, and refuses unsafe links, ownership and modes. review.db is initially an
empty placeholder, not a provisioned proposal ledger.

After separate explicit approval, the administrator may run
`systemctl daemon-reload` and `systemctl enable --now nexus-maintenance.service`.
Check `systemctl status nexus-maintenance.service` and
`journalctl -u nexus-maintenance.service`. Stop/disable with
`systemctl disable --now nexus-maintenance.service`; keep state for audit.
Never use a root launch of Python code copied from the agent's checkout.

This unit caps aggregate CPU to 50% of one CPU, memory to 256 MiB, and tasks to
16, and restricts network access to local Unix sockets. These limits are proposed
conservative defaults for inspection only. They are not suitable evidence of
safe full-stack candidate execution. The runtime has no namespace creation
privilege under this unit; a future separately reviewed worker must enforce its
own containment, resource limits and permissions. No automatic install, enable,
update, repair, rollback or deployment is authorized by this template.

Static systemd verification does not prove operational isolation. Validate
actual service activation, socket access from the intended UID, denial to other
UIDs, stop/restart, real memory/CPU restrictions, and application notifications
before production use. Inspection-only reports cannot claim full approval.
