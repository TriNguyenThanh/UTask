import { Fragment, memo, useMemo, type ReactNode } from "react";

type Alignment = "left" | "center" | "right";

type MarkdownBlock =
  | { type: "heading"; level: 1 | 2 | 3 | 4 | 5 | 6; text: string }
  | { type: "paragraph"; lines: string[] }
  | { type: "code"; language: string; code: string }
  | { type: "blockquote"; blocks: MarkdownBlock[] }
  | {
      type: "list";
      ordered: boolean;
      start: number;
      items: { checked: boolean | null; blocks: MarkdownBlock[] }[];
    }
  | {
      type: "table";
      headers: string[];
      alignments: Alignment[];
      rows: string[][];
    }
  | { type: "hr" };

const HEADING_RE = /^(#{1,6})\s+(.+?)\s*#*$/;
const FENCE_RE = /^(`{3,}|~{3,})([^\n]*)$/;
const HR_RE = /^(?:[-*_]\s*){3,}$/;
const UL_ITEM_RE = /^(\s*)([-*+])\s+(.*)$/;
const OL_ITEM_RE = /^(\s*)(\d+)\.\s+(.*)$/;
const TASK_PREFIX_RE = /^\[( |x|X)\]\s+(.*)$/;
const WORD_CHAR_RE = /[a-zA-Z0-9\p{L}]/u;
const ESCAPABLE_RE = /[\\`*_{}[\]()#+\-.!|>~]/;
const ALLOWED_PROTOCOLS = new Set(["http:", "https:", "mailto:"]);
const HEADING_CLASSES: Record<1 | 2 | 3 | 4 | 5 | 6, string> = {
  1: "text-[0.96rem] font-semibold tracking-tight",
  2: "text-[0.9rem] font-semibold",
  3: "text-[0.85rem] font-semibold",
  4: "text-[0.84rem] font-semibold",
  5: "text-[0.82rem] font-semibold text-muted-foreground",
  6: "text-[0.8rem] font-semibold text-muted-foreground",
};

function isSafeHref(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    return ALLOWED_PROTOCOLS.has(parsed.protocol) ? parsed.href : null;
  } catch {
    return null;
  }
}

function splitTableRow(line: string): string[] {
  const cells: string[] = [];
  let current = "";
  let inCode = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === "\\" && i + 1 < line.length && line[i + 1] === "|") {
      current += "|";
      i++;
      continue;
    }
    if (ch === "`") {
      inCode = !inCode;
      current += ch;
      continue;
    }
    if (ch === "|" && !inCode) {
      cells.push(current.trim());
      current = "";
      continue;
    }
    current += ch;
  }
  cells.push(current.trim());
  if (cells.length >= 2 && cells[0] === "" && line.trimStart().startsWith("|")) {
    cells.shift();
  }
  if (
    cells.length >= 2 &&
    cells.at(-1) === "" &&
    line.trimEnd().endsWith("|")
  ) {
    cells.pop();
  }
  return cells;
}

function parseTableSeparator(
  line: string,
  expectedColumns: number,
): Alignment[] | null {
  if (!line.includes("|") && !line.trim().startsWith("-")) {
    return null;
  }
  const cells = splitTableRow(line);
  if (cells.length !== expectedColumns || cells.length === 0) {
    return null;
  }
  const alignments: Alignment[] = [];
  for (const cell of cells) {
    if (!/^:?-{3,}:?$/.test(cell)) {
      return null;
    }
    const left = cell.startsWith(":");
    const right = cell.endsWith(":");
    let alignment: Alignment = "left";
    if (right) alignment = "right";
    if (left && right) alignment = "center";
    alignments.push(alignment);
  }
  return alignments;
}

function startsBlock(lines: string[], index: number): boolean {
  const line = lines[index];
  const trimmed = line.trim();
  if (!trimmed) {
    return true;
  }
  if (
    HEADING_RE.test(trimmed) ||
    FENCE_RE.test(trimmed) ||
    HR_RE.test(trimmed) ||
    trimmed.startsWith(">") ||
    UL_ITEM_RE.test(line) ||
    OL_ITEM_RE.test(line)
  ) {
    return true;
  }
  if (line.includes("|") && index + 1 < lines.length) {
    const headers = splitTableRow(line);
    if (headers.length >= 1 && parseTableSeparator(lines[index + 1], headers.length)) {
      return true;
    }
  }
  return false;
}

function parseList(
  lines: string[],
  startIndex: number,
): { block: Extract<MarkdownBlock, { type: "list" }>; nextIndex: number } {
  const firstLine = lines[startIndex];
  const ulMatch = UL_ITEM_RE.exec(firstLine);
  const olMatch = OL_ITEM_RE.exec(firstLine);
  const ordered = Boolean(olMatch);
  const baseIndent = (ulMatch?.[1] ?? olMatch?.[1] ?? "").length;
  const start = olMatch ? Number.parseInt(olMatch[2], 10) : 1;
  const items: Extract<MarkdownBlock, { type: "list" }>["items"] = [];

  let i = startIndex;
  while (i < lines.length) {
    const line = lines[i];
    const match = ordered ? OL_ITEM_RE.exec(line) : UL_ITEM_RE.exec(line);
    if (!match || match[1].length !== baseIndent) {
      break;
    }
    let body = match[3];
    let checked: boolean | null = null;
    if (!ordered) {
      const taskMatch = TASK_PREFIX_RE.exec(body);
      if (taskMatch) {
        checked = taskMatch[1].toLowerCase() === "x";
        body = taskMatch[2];
      }
    }

    const itemLines: string[] = [body];
    i++;
    while (i < lines.length) {
      const next = lines[i];
      if (!next.trim()) {
        let lookahead = i + 1;
        while (lookahead < lines.length && !lines[lookahead].trim()) {
          lookahead++;
        }
        if (lookahead >= lines.length) {
          i = lookahead;
          break;
        }
        const afterBlank = lines[lookahead];
        const nextMatch = ordered
          ? OL_ITEM_RE.exec(afterBlank)
          : UL_ITEM_RE.exec(afterBlank);
        if (nextMatch && nextMatch[1].length === baseIndent) {
          i = lookahead;
          break;
        }
        const indent = afterBlank.length - afterBlank.trimStart().length;
        if (indent > baseIndent) {
          itemLines.push("");
          i++;
          continue;
        }
        i = lookahead;
        return { block: { type: "list", ordered, start, items }, nextIndex: i };
      }

      const sameLevelUl = UL_ITEM_RE.exec(next);
      const sameLevelOl = OL_ITEM_RE.exec(next);
      const anySameOrLess =
        (sameLevelUl && sameLevelUl[1].length <= baseIndent) ||
        (sameLevelOl && sameLevelOl[1].length <= baseIndent);
      if (anySameOrLess) {
        break;
      }

      const nextIndent = next.length - next.trimStart().length;
      if (nextIndent > baseIndent) {
        const stripCount = Math.min(nextIndent, baseIndent + 2);
        itemLines.push(next.slice(stripCount));
        i++;
        continue;
      }

      if (startsBlock(lines, i)) {
        break;
      }
      itemLines.push(next.trimStart());
      i++;
    }

    items.push({ checked, blocks: parseBlocks(itemLines) });
  }

  return { block: { type: "list", ordered, start, items }, nextIndex: i };
}

export function parseBlocks(lines: string[]): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    const fenceMatch = FENCE_RE.exec(trimmed);
    if (fenceMatch) {
      const fenceChar = fenceMatch[1][0];
      const fenceLen = fenceMatch[1].length;
      const language = fenceMatch[2].trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length) {
        const candidate = lines[i].trim();
        if (
          candidate.startsWith(fenceChar.repeat(fenceLen)) &&
          candidate.replaceAll(fenceChar, "") === ""
        ) {
          i++;
          break;
        }
        codeLines.push(lines[i]);
        i++;
      }
      blocks.push({ type: "code", language, code: codeLines.join("\n") });
      continue;
    }

    const headingMatch = HEADING_RE.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length as 1 | 2 | 3 | 4 | 5 | 6;
      blocks.push({ type: "heading", level, text: headingMatch[2] });
      i++;
      continue;
    }

    if (HR_RE.test(trimmed)) {
      blocks.push({ type: "hr" });
      i++;
      continue;
    }

    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) {
        const stripped = lines[i].trimStart().slice(1);
        quoteLines.push(stripped.startsWith(" ") ? stripped.slice(1) : stripped);
        i++;
      }
      blocks.push({ type: "blockquote", blocks: parseBlocks(quoteLines) });
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length) {
      const headers = splitTableRow(line);
      const alignments =
        headers.length >= 1
          ? parseTableSeparator(lines[i + 1], headers.length)
          : null;
      if (alignments) {
        const rows: string[][] = [];
        i += 2;
        while (
          i < lines.length &&
          lines[i].trim() &&
          lines[i].includes("|") &&
          !FENCE_RE.test(lines[i].trim())
        ) {
          const cells = splitTableRow(lines[i]);
          const normalized = Array.from(
            { length: headers.length },
            (_, idx) => cells[idx] ?? "",
          );
          rows.push(normalized);
          i++;
        }
        blocks.push({ type: "table", headers, alignments, rows });
        continue;
      }
    }

    if (UL_ITEM_RE.test(line) || OL_ITEM_RE.test(line)) {
      const parsed = parseList(lines, i);
      blocks.push(parsed.block);
      i = parsed.nextIndex;
      continue;
    }

    const paragraphLines: string[] = [line];
    i++;
    while (i < lines.length && !startsBlock(lines, i)) {
      paragraphLines.push(lines[i]);
      i++;
    }
    blocks.push({ type: "paragraph", lines: paragraphLines });
  }

  return blocks;
}

function findInlineClosing(
  text: string,
  from: number,
  delimiter: string,
  wordBounded: boolean,
): number {
  const len = delimiter.length;
  let i = from;
  while (i <= text.length - len) {
    if (text[i] === "\\" && i + 1 < text.length) {
      i += 2;
      continue;
    }
    if (text[i] === "`") {
      let tickLen = 1;
      while (i + tickLen < text.length && text[i + tickLen] === "`") {
        tickLen++;
      }
      const closeIdx = text.indexOf("`".repeat(tickLen), i + tickLen);
      if (closeIdx !== -1) {
        i = closeIdx + tickLen;
        continue;
      }
      i += tickLen;
      continue;
    }
    if (text.startsWith(delimiter, i)) {
      if (len === 1 && text.startsWith(delimiter + delimiter, i)) {
        i += 2;
        continue;
      }
      const prev = i > 0 ? text[i - 1] : "";
      const next = i + len < text.length ? text[i + len] : "";
      const validNonSpace = prev !== "" && !/\s/.test(prev);
      const validBoundary = !wordBounded || !next || !WORD_CHAR_RE.test(next);
      if (validNonSpace && validBoundary) {
        return i;
      }
    }
    i++;
  }
  return -1;
}

function parseLink(
  text: string,
  start: number,
): { label: string; href: string; end: number } | null {
  let i = start + 1;
  let depth = 1;
  while (i < text.length && depth > 0) {
    if (text[i] === "\\" && i + 1 < text.length) {
      i += 2;
      continue;
    }
    if (text[i] === "`") {
      let tickLen = 1;
      while (i + tickLen < text.length && text[i + tickLen] === "`") {
        tickLen++;
      }
      const closeIdx = text.indexOf("`".repeat(tickLen), i + tickLen);
      if (closeIdx !== -1) {
        i = closeIdx + tickLen;
        continue;
      }
      i += tickLen;
      continue;
    }
    if (text[i] === "[") {
      depth++;
    } else if (text[i] === "]") {
      depth--;
      if (depth === 0) {
        break;
      }
    }
    i++;
  }
  if (depth !== 0 || i + 1 >= text.length || text[i + 1] !== "(") {
    return null;
  }
  const label = text.slice(start + 1, i);
  let j = i + 2;
  let parenDepth = 1;
  while (j < text.length && parenDepth > 0) {
    if (text[j] === "\\" && j + 1 < text.length) {
      j += 2;
      continue;
    }
    if (/\s/.test(text[j])) {
      return null;
    }
    if (text[j] === "(") {
      parenDepth++;
    } else if (text[j] === ")") {
      parenDepth--;
      if (parenDepth === 0) {
        break;
      }
    }
    j++;
  }
  if (parenDepth !== 0) {
    return null;
  }
  const rawUrl = text.slice(i + 2, j);
  const safeHref = isSafeHref(rawUrl);
  if (!safeHref) {
    return null;
  }
  return { label, href: safeHref, end: j + 1 };
}

function parseInline(text: string, depth = 0): ReactNode[] {
  if (!text) {
    return [];
  }
  if (depth > 4) {
    return [text];
  }
  const nodes: ReactNode[] = [];
  let buf = "";
  let keyIndex = 0;

  const flush = () => {
    if (buf) {
      nodes.push(buf);
      buf = "";
    }
  };

  let i = 0;
  while (i < text.length) {
    const ch = text[i];

    if (ch === "\\" && i + 1 < text.length && ESCAPABLE_RE.test(text[i + 1])) {
      buf += text[i + 1];
      i += 2;
      continue;
    }

    if (ch === "`") {
      let tickLen = 1;
      while (i + tickLen < text.length && text[i + tickLen] === "`") {
        tickLen++;
      }
      const closeIdx = text.indexOf("`".repeat(tickLen), i + tickLen);
      if (closeIdx !== -1) {
        flush();
        const codeText = text.slice(i + tickLen, closeIdx);
        nodes.push(
          <code
            key={`code-${keyIndex++}`}
            className="rounded bg-muted px-1 py-0.5 font-mono text-[0.78rem] text-foreground"
          >
            {codeText}
          </code>,
        );
        i = closeIdx + tickLen;
        continue;
      }
      buf += text.slice(i, i + tickLen);
      i += tickLen;
      continue;
    }

    if (ch === "[" && (i === 0 || text[i - 1] !== "!")) {
      const link = parseLink(text, i);
      if (link) {
        flush();
        nodes.push(
          <a
            key={`link-${keyIndex++}`}
            href={link.href}
            target="_blank"
            rel="noopener noreferrer"
            className="break-all font-medium text-[#5645d4] underline underline-offset-2 hover:text-[#4837c4]"
          >
            {parseInline(link.label, depth + 1)}
          </a>,
        );
        i = link.end;
        continue;
      }
    }

    if (ch === "*" || ch === "_" || (ch === "~" && text[i + 1] === "~")) {
      const wordBounded = ch === "_";
      const prevChar = i > 0 ? text[i - 1] : "";
      const candidates =
        ch === "~"
          ? ["~~"]
          : [ch.repeat(3), ch.repeat(2), ch];

      let matched = false;
      for (const delim of candidates) {
        if (!text.startsWith(delim, i)) {
          continue;
        }
        const nextChar =
          i + delim.length < text.length ? text[i + delim.length] : "";
        if (!nextChar || /\s/.test(nextChar)) {
          continue;
        }
        if (wordBounded && prevChar && WORD_CHAR_RE.test(prevChar)) {
          continue;
        }
        const closeIdx = findInlineClosing(
          text,
          i + delim.length,
          delim,
          wordBounded,
        );
        if (closeIdx !== -1) {
          flush();
          const inner = text.slice(i + delim.length, closeIdx);
          const children = parseInline(inner, depth + 1);
          if (delim === "~~") {
            nodes.push(<del key={`del-${keyIndex++}`}>{children}</del>);
          } else if (delim.length === 3) {
            nodes.push(
              <strong key={`strong-em-${keyIndex++}`}>
                <em>{children}</em>
              </strong>,
            );
          } else if (delim.length === 2) {
            nodes.push(<strong key={`strong-${keyIndex++}`}>{children}</strong>);
          } else {
            nodes.push(<em key={`em-${keyIndex++}`}>{children}</em>);
          }
          i = closeIdx + delim.length;
          matched = true;
          break;
        }
      }
      if (matched) {
        continue;
      }
    }

    buf += ch;
    i++;
  }

  flush();
  return nodes;
}

function renderInlineLines(lines: string[]): ReactNode {
  return lines.map((line, index) => (
    <Fragment key={index}>
      {index > 0 ? <br /> : null}
      {parseInline(line)}
    </Fragment>
  ));
}

function renderBlocks(blocks: readonly MarkdownBlock[], prefix = "b"): ReactNode {
  return blocks.map((block, index) => {
    const key = `${prefix}-${index}`;
    switch (block.type) {
      case "heading": {
        const Tag = `h${block.level}` as const;
        return (
          <Tag key={key} className={HEADING_CLASSES[block.level]}>
            {parseInline(block.text)}
          </Tag>
        );
      }
      case "paragraph":
        return (
          <p key={key} className="leading-relaxed">
            {renderInlineLines(block.lines)}
          </p>
        );
      case "code":
        return (
          <div
            key={key}
            className="overflow-hidden rounded-md border bg-muted/40"
          >
            {block.language ? (
              <div className="border-b bg-muted/60 px-2.5 py-1 font-mono text-[0.68rem] text-muted-foreground">
                {block.language}
              </div>
            ) : null}
            <pre className="overflow-x-auto px-2.5 py-2 font-mono text-[0.76rem] leading-relaxed">
              <code>{block.code}</code>
            </pre>
          </div>
        );
      case "blockquote":
        return (
          <blockquote
            key={key}
            className="space-y-1.5 rounded-r border-l-2 border-[#5645d4]/45 bg-[#eeecfa]/25 py-1 pl-3 pr-2 text-muted-foreground"
          >
            {renderBlocks(block.blocks, `${key}-q`)}
          </blockquote>
        );
      case "hr":
        return <hr key={key} className="my-2 border-border" />;
      case "list": {
        const ListTag = block.ordered ? "ol" : "ul";
        const hasTasks =
          !block.ordered && block.items.some((item) => item.checked !== null);
        return (
          <ListTag
            key={key}
            start={block.ordered && block.start !== 1 ? block.start : undefined}
            className={`space-y-1 ${
              hasTasks
                ? "list-none pl-1"
                : block.ordered
                  ? "list-decimal pl-5"
                  : "list-disc pl-5"
            }`}
          >
            {block.items.map((item, itemIndex) => (
              <li key={`${key}-i-${itemIndex}`} className="leading-relaxed">
                {item.checked !== null ? (
                  <div className="flex items-start gap-1.5">
                    <span
                      aria-hidden="true"
                      className={`mt-1 inline-flex size-3.5 shrink-0 items-center justify-center rounded-[3px] border text-[10px] font-bold ${
                        item.checked
                          ? "border-[#5645d4] bg-[#5645d4] text-white"
                          : "border-border bg-background"
                      }`}
                    >
                      {item.checked ? "✓" : ""}
                    </span>
                    <div className="min-w-0 flex-1 space-y-1">
                      {renderBlocks(item.blocks, `${key}-${itemIndex}`)}
                    </div>
                  </div>
                ) : item.blocks.length === 1 &&
                  item.blocks[0].type === "paragraph" ? (
                  renderInlineLines(item.blocks[0].lines)
                ) : (
                  <div className="space-y-1">
                    {renderBlocks(item.blocks, `${key}-${itemIndex}`)}
                  </div>
                )}
              </li>
            ))}
          </ListTag>
        );
      }
      case "table":
        return (
          <div
            key={key}
            className="overflow-x-auto rounded-md border bg-background"
          >
            <table className="w-full text-[0.76rem]">
              <thead className="bg-muted/40">
                <tr>
                  {block.headers.map((header, colIndex) => {
                    const align = block.alignments[colIndex] ?? "left";
                    return (
                      <th
                        key={colIndex}
                        scope="col"
                        className={`px-2.5 py-1.5 font-medium ${
                          align === "right"
                            ? "text-right"
                            : align === "center"
                              ? "text-center"
                              : "text-left"
                        }`}
                      >
                        {parseInline(header)}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y">
                {block.rows.map((row, rowIndex) => (
                  <tr key={rowIndex}>
                    {row.map((cell, colIndex) => {
                      const align = block.alignments[colIndex] ?? "left";
                      return (
                        <td
                          key={colIndex}
                          className={`px-2.5 py-1.5 ${
                            align === "right"
                              ? "text-right tabular-nums"
                              : align === "center"
                                ? "text-center"
                                : "text-left"
                          }`}
                        >
                          {parseInline(cell)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
    }
  });
}

export const ChatMarkdown = memo(function ChatMarkdown({
  text,
}: Readonly<{ text: string }>) {
  const blocks = useMemo(() => {
    const normalized = text.replace(/\r\n?/g, "\n");
    return parseBlocks(normalized.split("\n"));
  }, [text]);

  return (
    <div className="space-y-2 break-words text-[0.84rem]">{renderBlocks(blocks)}</div>
  );
});
