import { expect, test } from "vitest";
import { isHealthy } from "./health";
test("accepts expected backend", () => expect(isHealthy({status:"ok",database:"ok",version:"1.0.0"})).toBe(true));
test("rejects invalid response", () => { for (const v of [null, {}, {status:"ok"}, {status:"ok",database:"ok",version:"2"}, {status:"ok",database:"ok",version:"0.1.0"}]) expect(isHealthy(v)).toBe(false); });
