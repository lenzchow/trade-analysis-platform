import { describe, expect, it, vi } from "vitest";
import { createStrategy } from "./platformApi";

describe("platform api", () => {
  it("serializes a strategy draft to the backend", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ id: "s1" }), { status: 200 }));
    await createStrategy({ symbol: "AAPL", name: "均线", entry: [], exit: [] });
    expect(fetchMock).toHaveBeenCalledWith("/api/strategies", expect.objectContaining({ method: "POST" }));
    fetchMock.mockRestore();
  });
});
