import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { hasValidServiceKey, SERVICE_KEY_HEADER } from "@/lib/serviceAuth";

function requestWith(key?: string) {
  return new Request("http://localhost/api/internal/x", {
    headers: key === undefined ? {} : { [SERVICE_KEY_HEADER]: key },
  });
}

describe("hasValidServiceKey", () => {
  const original = process.env.AGENT_SERVICE_KEY;
  beforeEach(() => {
    process.env.AGENT_SERVICE_KEY = "tajni-kljuc";
  });
  afterEach(() => {
    process.env.AGENT_SERVICE_KEY = original;
  });

  it("prihvata tačan ključ", () => {
    expect(hasValidServiceKey(requestWith("tajni-kljuc"))).toBe(true);
  });

  it("odbija pogrešan ključ, ključ druge dužine i zahtev bez ključa", () => {
    expect(hasValidServiceKey(requestWith("tajni-kljuX"))).toBe(false);
    expect(hasValidServiceKey(requestWith("kratak"))).toBe(false);
    expect(hasValidServiceKey(requestWith())).toBe(false);
  });

  it("odbija sve ako ključ nije podešen na serveru", () => {
    delete process.env.AGENT_SERVICE_KEY;
    expect(hasValidServiceKey(requestWith(""))).toBe(false);
    expect(hasValidServiceKey(requestWith("tajni-kljuc"))).toBe(false);
  });
});
