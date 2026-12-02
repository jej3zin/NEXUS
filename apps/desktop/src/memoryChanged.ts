// In-memory invalidation only. Never copy memory contents into event payloads.
export const memoryChangedEvent="nexus:memory-changed";
export function memoryChanged(){window.dispatchEvent(new Event(memoryChangedEvent));}
