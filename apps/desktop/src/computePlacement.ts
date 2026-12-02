export type Capacity = { cpu: number | null; ramMib: number | null; gpuMib: number | null; npu?: number | null };
export type ComputeNode = Capacity & { id: string; name: string; cost?: number; peer?: string; model?: string };

export function isComputeNode(value: unknown): value is ComputeNode {
  if (!value || typeof value !== "object") return false;
  const { id, name, cpu, ramMib, gpuMib, npu, cost, model, peer } = value as Partial<ComputeNode>;
  return typeof id === "string" && id.length === 36 &&
    typeof name === "string" && Boolean(name.trim()) && name.length <= 60 &&
    typeof cpu === "number" && Number.isInteger(cpu) && cpu >= 1 && cpu <= 4096 &&
    typeof ramMib === "number" && Number.isInteger(ramMib) && ramMib >= 1 && ramMib <= 16_777_216 &&
    (npu === undefined || (typeof npu === "number" && Number.isInteger(npu) && npu >= 0 && npu <= 256)) &&
    (peer === undefined || (typeof peer === "string" && peer !== "local" && /^[a-z][a-z0-9_-]{0,31}$/.test(peer))) &&
    (cost === undefined || (typeof cost === "number" && Number.isInteger(cost) && cost >= 0 && cost <= 10000)) &&
    (model === undefined || typeof model === "string" && /^[0-9a-f]{64}$/.test(model)) &&
    typeof gpuMib === "number" && Number.isInteger(gpuMib) && gpuMib >= 0 && gpuMib <= 16_777_216;
}

type Requirements = { cpu: number; ramMib: number; gpuMib: number; npu?: number; model?: string };
type CapacityIssue = {
  resource: keyof Capacity;
  required: number;
  available: number | null;
};

function evaluate(node: ComputeNode, request: Requirements, included: boolean) {
  const issues: CapacityIssue[] = [];
  if (included) {
    for (const resource of ["cpu", "ramMib", "gpuMib", "npu"] as const) {
      const required = request[resource] ?? 0;
      const available = node[resource] ?? null;
      if (required > 0 && (available === null || available < required)) {
        issues.push({ resource, required, available });
      }
    }
  }
  return { node, included, issues, modelMismatch: included && Boolean(request.model && request.model !== node.model) };
}

export function planPlacement(
  local: ComputeNode,
  candidates: readonly ComputeNode[],
  request: Requirements,
  allowOtherNodes: boolean,
) {
  const assessments = [
    evaluate(local, request, true),
    ...candidates.map(node => evaluate(node, request, allowOtherNodes)),
  ];
  const eligible = assessments.filter(result => result.included && !result.issues.length && !result.modelMismatch);
  return {
    recommended: eligible.find(result => result.node.id === local.id)?.node ??
      eligible.sort((a,b) => (a.node.cost ?? Infinity) - (b.node.cost ?? Infinity))[0]?.node ?? null,
    assessments,
  };
}
