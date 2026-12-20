const MS_URL = /https:\/\/learn\.microsoft\.com\/[^\s)<>"]*[^\s).,;<>"]/g;

export function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Split YAML prose into paragraphs of escaped HTML; Microsoft docs URLs become links. */
export function paragraphs(text: string): string[] {
  return text
    .trim()
    .split(/\n{2,}/)
    .map((p) =>
      escapeHtml(p.replace(/\s*\n\s*/g, " ")).replace(
        MS_URL,
        (u) => `<a href="${u}" rel="noopener noreferrer">${u}</a>`,
      ),
    );
}

export function recordsLabel(n: number): string {
  return `${n} ${n === 1 ? "record" : "records"}`;
}
