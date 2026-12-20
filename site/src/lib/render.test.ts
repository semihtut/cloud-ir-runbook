import { describe, expect, it } from "vitest";
import { renderResult } from "./render";

const col = (name: string) => ({ name, type: "string" });

describe("renderResult", () => {
  it("renders header, table and null cells", () => {
    const html = renderResult({ columns: [col("A"), col("B")], rows: [["x", null]], rowCount: 1 }, "T");
    expect(html).toContain('<p class="result-head">1 record · pre-recorded on synthetic data</p>');
    expect(html).toContain('<p class="result-note">Recorded with anchor 2026-12-03; the copied query uses now().</p>');
    expect(html).toContain('<td class="null" aria-label="null"></td>');
    expect(html).toContain("<th scope=\"col\">A</th>");
  });
  it("escapes markup, ampersands and quotes in cells and column names", () => {
    const html = renderResult(
      { columns: [col("<i>c</i>")], rows: [['<b>x</b> & "q"']], rowCount: 1 }, 'a "title"');
    expect(html).not.toContain("<b>");
    expect(html).not.toContain("<i>");
    expect(html).toContain("&lt;b&gt;x&lt;/b&gt; &amp; &quot;q&quot;");
    expect(html).toContain("a &quot;title&quot;");
  });
  it("keeps commas and newlines in a cell", () => {
    const html = renderResult({ columns: [col("A")], rows: [["a, b\nc"]], rowCount: 1 }, "T");
    expect(html).toContain("<td>a, b\nc</td>");
  });
  it("renders a header-only table with an empty-state line for zero rows", () => {
    const html = renderResult({ columns: [col("A")], rows: [], rowCount: 0 }, "T");
    expect(html).toContain("0 records · pre-recorded on synthetic data");
    expect(html).toContain('<p class="empty">No records.</p>');
    expect(html).toContain("<th scope=\"col\">A</th>");
    expect(html).not.toContain("<td");
  });
  it("stringifies non-string cells", () => {
    expect(renderResult({ columns: [col("N")], rows: [[3]], rowCount: 1 }, "T")).toContain("<td>3</td>");
  });
});
