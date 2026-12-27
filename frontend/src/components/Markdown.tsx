import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { resolveRepoPath } from "../format";

// Markdown from repos and issues is data. react-markdown does not render raw
// HTML, so nothing in a doc can inject markup or script here.

interface MdNode { type: string; value?: string; url?: string; children?: MdNode[] }

/** Turn bare `#123` in text into links to the repo's issue/PR. */
function remarkIssueRefs(repo: string) {
  const pattern = /(^|[^\w/&])#(\d{1,6})\b/g;
  const walk = (node: MdNode) => {
    if (!node.children || node.type === "link" || node.type === "inlineCode" || node.type === "code") return;
    const next: MdNode[] = [];
    for (const child of node.children) {
      if (child.type !== "text" || !child.value) {
        walk(child);
        next.push(child);
        continue;
      }
      let last = 0;
      const text = child.value;
      for (const match of text.matchAll(pattern)) {
        const start = match.index! + match[1].length;
        if (start > last) next.push({ type: "text", value: text.slice(last, start) });
        next.push({ type: "link", url: `https://github.com/${repo}/issues/${match[2]}`, children: [{ type: "text", value: `#${match[2]}` }] });
        last = start + match[2].length + 1;
      }
      if (last < text.length) next.push({ type: "text", value: text.slice(last) });
    }
    node.children = next;
  };
  return () => (tree: MdNode) => walk(tree);
}

/** `docHref` maps a repo-relative path to an in-app link (or null to link to GitHub). */
export function Markdown({ text, repo, fromPath, docHref }: {
  text: string; repo: string; fromPath?: string; docHref?: (path: string) => string | null;
}) {
  const components: Components = {
    a({ href = "", children }) {
      const repoPath = fromPath !== undefined ? resolveRepoPath(fromPath, href) : null;
      if (repoPath !== null) {
        const local = docHref?.(repoPath);
        return <a href={local ?? `https://github.com/${repo}/blob/HEAD/${repoPath}`} target={local ? undefined : "_blank"} rel="noreferrer">{children}</a>;
      }
      if (href.startsWith("#")) return <span>{children}</span>;
      return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
    },
    img({ src, alt }) {
      // Don't fetch arbitrary images from repo content; link to them instead.
      return typeof src === "string" ? <a href={src} target="_blank" rel="noreferrer">[image: {alt || "untitled"}]</a> : null;
    },
    input(props) {
      return <input {...props} disabled readOnly />;
    },
  };
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkIssueRefs(repo)]} components={components}>{text}</ReactMarkdown>
    </div>
  );
}
