export type Capacity = { cpu: number | null; ramMib: number | null; gpuMib: number | null };
export type ComputeNode = Capacity & { id: string; name: string };

export function isComputeNode(value: unknown): value is ComputeNode {
  if (!value || typeof value !== "object") return false;
  const { id, name, cpu, ramMib, gpuMib } = value as Partial<ComputeNode>;
  return typeof id === "string" && id.length === 36 &&
    typeof name === "string" && Boolean(name.trim()) && name.length <= 60 &&
    typeof cpu === "number" && Number.isInteger(cpu) && cpu >= 1 && cpu <= 4096 &&
    typeof ramMib === "number" && Number.isInteger(ramMib) && ramMib >= 1 && ramMib <= 16_777_216 &&
    typeof gpuMib === "number" && Number.isInteger(gpuMib) && gpuMib >= 0 && gpuMib <= 16_777_216;
}

type Requirements = { cpu: number; ramMib: number; gpuMib: number };
type CapacityIssue = {
  resource: keyof Requirements;
  required: number;
  available: number | null;
};

function evaluate(node: ComputeNode, request: Requirements, included: boolean) {
  const issues: CapacityIssue[] = [];
  if (included) {
    for (const resource of ["cpu", "ramMib", "gpuMib"] as const) {
      const required = request[resource];
      const available = node[resource];
      if (required > 0 && (available === null || available < required)) {
        issues.push({ resource, required, available });
      }
    }
  }
  return { node, included, issues };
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
  return {
    recommended: assessments.find(result => result.included && result.issues.length === 0)?.node ?? null,
    assessments,
  };
}
