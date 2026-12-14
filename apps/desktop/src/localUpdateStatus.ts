type Observation = {
  state: string;
  stale?: boolean;
  dirty?: boolean;
  base_sha?: string;
  head_sha?: string;
};

export function parseUpdateStatus(value: unknown) {
  function object(raw: unknown): Record<string, unknown> {
    if (!raw || typeof raw !== "object" || Array.isArray(raw))
      throw Error("Invalid update status");
    return raw as Record<string, unknown>;
  }

  function observation(raw: unknown, remote: boolean): Observation {
    const row = object(raw);
    const state = row.state;
    if (typeof state !== "string") throw Error("Invalid monitor state");

    if (["unavailable", "invalid"].includes(state))
      return {state};

    if (typeof row.stale !== "boolean" ||
        typeof row.checked_at !== "string" ||
        !Number.isFinite(Date.parse(row.checked_at)))
      throw Error("Invalid observation");

    const stale = row.stale ||
      Date.parse(row.checked_at) > Date.now() ||
      Date.now() - Date.parse(row.checked_at) > (remote ? 45 : 20) * 60000;

    if (["blocked", "disabled", "manual_required", "network_denied"].includes(state))
      return {state, stale};

    if (!["up_to_date", "review_required"].includes(state))
      throw Error("Invalid monitor state");

    const sha = /^[0-9a-f]{40}$/;
    if (typeof row.base_sha !== "string" || !sha.test(row.base_sha) ||
        typeof row.head_sha !== "string" || !sha.test(row.head_sha) ||
        typeof row.dirty !== "boolean" ||
        row.network_requested !== remote ||
        row.update_available !== (row.base_sha !== row.head_sha) ||
        (state === "review_required") !== row.update_available)
      throw Error("Invalid candidate");

    return {
      state, stale, dirty: row.dirty,
      base_sha: row.base_sha, head_sha: row.head_sha
    };
  }

  const root = object(value);
  if (root.automatic_installation_enabled !== false)
    throw Error("Unexpected installation authority");

  return {
    local: observation(root.local, false),
    remote: observation(root.remote, true)
  };
}

export function observationLabel(row: Observation): string {
  if (row.stale) return "Relatório vencido";
  if (row.dirty) return "Workspace com alterações; revisão necessária";
  switch (row.state) {
    case "up_to_date": return "Nenhuma atualização identificada";
    case "review_required": return "Candidata identificada; revisão necessária";
    case "blocked": return "Monitor bloqueado";
    case "disabled": return "Monitor desativado";
    case "manual_required": return "Consulta manual necessária";
    case "network_denied": return "Rede não autorizada";
    default: return "Estado indisponível ou inválido";
  }
}
