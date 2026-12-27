import { describe, expect, it } from "vitest";
import { appHref, parseHash } from "./route";

describe("parseHash", () => {
  it("routes home, to-dos and apps", () => {
    expect(parseHash("").page).toBe("home");
    expect(parseHash("#/").page).toBe("home");
    expect(parseHash("#/todos").page).toBe("todos");
    expect(parseHash("#/apps/web")).toMatchObject({ page: "app", app: "web", tab: "overview" });
    expect(parseHash("#/apps/web/needs")).toMatchObject({ page: "app", app: "web", tab: "needs" });
  });
  it("falls back to the overview tab for unknown tabs", () => {
    expect(parseHash("#/apps/web/bogus")).toMatchObject({ app: "web", tab: "overview" });
  });
  it("keeps query params", () => {
    const r = parseHash("#/apps/web/docs?repo=o%2Fr&path=docs%2Fa.md");
    expect(r.params.get("repo")).toBe("o/r");
    expect(r.params.get("path")).toBe("docs/a.md");
  });
});

describe("appHref", () => {
  it("round-trips through parseHash", () => {
    const href = appHref("web", "docs", { repo: "o/r", path: "README.md" });
    expect(href).toBe("#/apps/web/docs?repo=o%2Fr&path=README.md");
    expect(parseHash(href)).toMatchObject({ app: "web", tab: "docs" });
    expect(appHref("web")).toBe("#/apps/web");
  });
});
