import { describe, expect, it } from "vitest";
import { age, compact, labelInk, priorityLabel, resolveRepoPath, shortDay, timeAgo } from "./format";

describe("timeAgo", () => {
  const now = new Date("2026-11-09T12:00:00Z");
  it("handles missing and recent values", () => {
    expect(timeAgo(null, now)).toBe("never");
    expect(timeAgo("2026-11-09T11:59:40Z", now)).toBe("just now");
  });
  it("picks the largest whole unit", () => {
    expect(timeAgo("2026-11-09T11:55:00Z", now)).toBe("5 minutes ago");
    expect(timeAgo("2026-11-09T09:00:00Z", now)).toBe("3 hours ago");
    expect(timeAgo("2026-11-08T12:00:00Z", now)).toBe("yesterday");
  });
});

describe("age", () => {
  const now = new Date("2026-11-30T12:00:00Z");
  it("uses compact units", () => {
    expect(age("2026-11-30T08:00:00Z", now)).toBe("today");
    expect(age("2026-11-27T12:00:00Z", now)).toBe("3d");
    expect(age("2026-11-02T12:00:00Z", now)).toBe("4w");
    expect(age("2026-06-30T12:00:00Z", now)).toBe("5mo");
    expect(age("2023-11-30T12:00:00Z", now)).toBe("3y");
  });
});

describe("compact and labels", () => {
  it("keeps small numbers exact and compacts large ones", () => {
    expect(compact(1284)).toBe("1,284");
    expect(compact(12_900)).toBe("12.9K");
  });
  it("maps priority ranks", () => {
    expect(priorityLabel(0)).toBe("P0");
    expect(priorityLabel(null)).toBeNull();
    expect(priorityLabel(99)).toBeNull();
  });
  it("picks readable ink for label colours", () => {
    expect(labelInk("ffffff")).toBe("#1b1f24");
    expect(labelInk("0e8a16")).toBe("#ffffff");
    expect(labelInk("nope")).toBe("inherit");
  });
});

describe("resolveRepoPath", () => {
  it("resolves relative links against the doc's folder", () => {
    expect(resolveRepoPath("docs/decisions/0004.md", "../setup.md")).toBe("docs/setup.md");
    expect(resolveRepoPath("STATE.md", "docs/deploy.md#rollback")).toBe("docs/deploy.md");
    expect(resolveRepoPath("docs/a.md", "/README.md")).toBe("README.md");
  });
  it("leaves external links and anchors alone", () => {
    expect(resolveRepoPath("README.md", "https://example.com")).toBeNull();
    expect(resolveRepoPath("README.md", "mailto:a@b.c")).toBeNull();
    expect(resolveRepoPath("README.md", "#section")).toBeNull();
  });
});

describe("shortDay", () => {
  it("drops the time", () => {
    expect(shortDay("2026-11-09T12:00:00Z")).toBe("Nov 9");
    expect(shortDay(null)).toBe("—");
  });
});
