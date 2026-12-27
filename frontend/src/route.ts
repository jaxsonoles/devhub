import { useEffect, useState } from "react";

export const APP_TABS = ["overview", "needs", "agents", "health", "docs", "todos"] as const;
export type AppTab = (typeof APP_TABS)[number];

export type Route =
  | { page: "home"; params: URLSearchParams }
  | { page: "todos"; params: URLSearchParams }
  | { page: "app"; app: string; tab: AppTab; params: URLSearchParams };

/** `#/`, `#/todos`, `#/apps/<id>`, `#/apps/<id>/<tab>?query` */
export function parseHash(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const params = new URLSearchParams(query);
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "todos") return { page: "todos", params };
  if (parts[0] === "apps" && parts[1]) {
    const tab = (APP_TABS as readonly string[]).includes(parts[2]) ? (parts[2] as AppTab) : "overview";
    return { page: "app", app: parts[1], tab, params };
  }
  return { page: "home", params };
}

export function appHref(app: string, tab: AppTab = "overview", params?: Record<string, string>): string {
  const q = params ? new URLSearchParams(params).toString() : "";
  return `#/apps/${encodeURIComponent(app)}${tab === "overview" ? "" : `/${tab}`}${q ? `?${q}` : ""}`;
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => { setRoute(parseHash(window.location.hash)); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
