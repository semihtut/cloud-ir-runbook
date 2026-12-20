import { escapeHtml, recordsLabel } from "./text";

export interface QueryResult {
  columns: { name: string; type: string }[];
  rows: unknown[][];
  rowCount: number;
}

export const ANCHOR_NOTE = "Recorded with anchor 2026-12-03; the copied query uses now().";

export function resultHeader(rowCount: number): string {
  return `${recordsLabel(rowCount)} · pre-recorded on synthetic data`;
}

/** Escaped HTML for a recorded result: header line, optional empty-state line, table. */
export function renderResult(result: QueryResult, title: string): string {
  const head = result.columns.map((c) => `<th scope="col">${escapeHtml(c.name)}</th>`).join("");
  const body = result.rows
    .map((row) =>
      "<tr>" + row.map((cell) =>
        cell === null || cell === undefined
          ? '<td class="null" aria-label="null"></td>'
          : `<td>${escapeHtml(typeof cell === "string" ? cell : JSON.stringify(cell))}</td>`,
      ).join("") + "</tr>",
    ).join("");
  return (
    `<p class="result-head">${resultHeader(result.rowCount)}</p>` +
    `<p class="result-note">${ANCHOR_NOTE}</p>` +
    (result.rowCount === 0 ? '<p class="empty">No records.</p>' : "") +
    `<div class="table-wrap" tabindex="0" role="region" aria-label="${escapeHtml(`Result of ${title}`)}">` +
    `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`
  );
}
