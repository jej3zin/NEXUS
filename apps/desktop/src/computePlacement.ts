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

export function planPlacement(
  local: ComputeNode | null,
  candidates: readonly ComputeNode[],
  request: { cpu: number; ramMib: number; gpuMib: number },
  allowOtherNodes: boolean,
) {
  const matches = (node: ComputeNode) =>
    node.cpu !== null && node.cpu >= request.cpu &&
    node.ramMib !== null && node.ramMib >= request.ramMib &&
    (request.gpuMib === 0 || (node.gpuMib !== null && node.gpuMib >= request.gpuMib));

  if (local && matches(local)) return local;
  if (!allowOtherNodes) return null;
  return candidates.find(matches) ?? null;
}
