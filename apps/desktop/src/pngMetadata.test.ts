import { expect, it } from "vitest";
import { pngDimensions } from "./pngMetadata";

it("reads PNG dimensions and rejects invalid or oversized headers", () => {
  const bytes = Uint8Array.from([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,0,20,0,0,0,10]);
  expect(pngDimensions(bytes)).toEqual({ width: 20, height: 10 });
  expect(() => pngDimensions(bytes.slice(0, 20))).toThrow();
  bytes[16] = 1;
  expect(() => pngDimensions(bytes)).toThrow();
});
