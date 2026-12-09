import type { UiCopy } from "./i18n";
import { Fragment, ReactNode, useEffect, useState } from "react";
import { CheckIcon, CopyIcon } from "./icons";

function CodeBlock({
  lang,
  code,
  copy,
}: {
  lang: string;
  code: string;
  copy: UiCopy;
}) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be restricted in some webview contexts
    }
  }

  return (
    <div className="code-block">
      <div className="code-block-bar">
        <span>{lang || copy.chat.codeFallback}</span>
        <button type="button" className="code-copy-btn" onClick={handleCopy}>
          {copied ? <CheckIcon /> : <CopyIcon />}
          {copied ? copy.chat.copied : copy.chat.copy}
        </button>
      </div>
      <pre className="code-pre">
        <code>{code}</code>
      </pre>
    </div>
  );
}

const INLINE_TOKEN_RE =
  /(`[^`\n]+`)|(\[([^\]]+)\]\((https?:\/\/[^\s)]+)\))|(\*\*\*([^*\n]+?)\*\*\*)|(\*\*([^*\n]+?)\*\*)|(__([^_\n]+?)__)|(~~([^~\n]+?)~~)|(\*([^\s*](?:[^*\n]*?[^\s*])?)\*)/g;

export function renderInline(text: string, keyPrefix = "in"): ReactNode[] {
  if (!text) return [];
  const nodes: ReactNode[] = [];
  let lastIdx = 0;
  let match: RegExpExecArray | null;
  const regex = new RegExp(INLINE_TOKEN_RE.source, "g");
  let tokenIdx = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(
        <Fragment key={`${keyPrefix}-t-${tokenIdx++}`}>
          {text.slice(lastIdx, match.index)}
        </Fragment>
      );
    }

    const key = `${keyPrefix}-m-${tokenIdx++}`;
    if (match[1]) {
      // `inline code`
      nodes.push(
        <code key={key} className="inline-code">
          {match[1].slice(1, -1)}
        </code>
      );
    } else if (match[2]) {
      // [label](https://...)
      nodes.push(
        <a
          key={key}
          className="prose-link"
          href={match[4]}
          target="_blank"
          rel="noopener noreferrer"
        >
          {renderInline(match[3], key)}
        </a>
      );
    } else if (match[5]) {
      // ***bold italic***
      nodes.push(
        <strong key={key} className="prose-strong">
          <em>{renderInline(match[6], key)}</em>
        </strong>
      );
    } else if (match[7]) {
      // **bold**
      nodes.push(
        <strong key={key} className="prose-strong">
          {renderInline(match[8], key)}
        </strong>
      );
    } else if (match[9]) {
      // __bold__
      nodes.push(
        <strong key={key} className="prose-strong">
          {renderInline(match[10], key)}
        </strong>
      );
    } else if (match[11]) {
      // ~~strikethrough~~
      nodes.push(<del key={key}>{renderInline(match[12], key)}</del>);
    } else if (match[13]) {
      // *italic*
      nodes.push(<em key={key}>{renderInline(match[14], key)}</em>);
    }

    lastIdx = regex.lastIndex;
  }

  if (lastIdx < text.length) {
    nodes.push(<Fragment key={`${keyPrefix}-end`}>{text.slice(lastIdx)}</Fragment>);
  }

  return nodes;
}

interface SubListItem {
  ordered: boolean;
  num?: number;
  text: string;
}

interface ListItemNode {
  num?: number;
  text: string;
  children: SubListItem[];
}

type Align = "left" | "center" | "right";

type MarkdownBlock =
  | { type: "heading"; level: 1 | 2 | 3 | 4; text: string }
  | { type: "code"; lang: string; code: string }
  | { type: "hr" }
  | { type: "blockquote"; lines: string[] }
  | { type: "list"; ordered: boolean; start: number; items: ListItemNode[] }
  | { type: "table"; headers: string[]; aligns: Align[]; rows: string[][] }
  | { type: "paragraph"; lines: string[] };

const FENCE_OPEN_RE = /^\s*(`{3,}|~{3,})\s*([a-zA-Z0-9_+-]*)\s*$/;
const HR_RE = /^\s*(?:---+|___+|\*\*\*+)\s*$/;
const HEADING_RE = /^\s*(#{1,4})\s+(.+?)\s*#*\s*$/;
const BLOCKQUOTE_RE = /^\s*>\s?(.*)$/;
const ORDERED_RE = /^(\s*)(\d+)[.)]\s+(.+)$/;
const UNORDERED_RE = /^(\s*)[-*+]\s+(.+)$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?(?:\s*\|\s*:?-{2,}:?)+\s*\|?\s*$/;

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function parseTableAligns(sepLine: string, count: number): Align[] {
  const raw = splitTableRow(sepLine);
  const aligns: Align[] = [];
  for (let i = 0; i < count; i++) {
    const cell = raw[i] ?? "";
    if (cell.startsWith(":") && cell.endsWith(":")) aligns.push("center");
    else if (cell.endsWith(":")) aligns.push("right");
    else aligns.push("left");
  }
  return aligns;
}

export function parseMarkdownBlocks(raw: string): MarkdownBlock[] {
  const lines = raw.replace(/\r\n?/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Blank line
    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block (streaming-safe: renders even before closing fence arrives)
    const fenceMatch = FENCE_OPEN_RE.exec(line);
    if (fenceMatch) {
      const fenceChars = fenceMatch[1];
      const lang = fenceMatch[2] ?? "";
      const codeLines: string[] = [];
      i++;
      const closeRe = new RegExp(`^\\s*${fenceChars[0]}{${fenceChars.length},}\\s*$`);
      while (i < lines.length && !closeRe.test(lines[i])) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++; // consume closing fence
      blocks.push({ type: "code", lang, code: codeLines.join("\n") });
      continue;
    }

    // Heading
    const headingMatch = HEADING_RE.exec(line);
    if (headingMatch) {
      const level = Math.min(4, headingMatch[1].length) as 1 | 2 | 3 | 4;
      blocks.push({ type: "heading", level, text: headingMatch[2] });
      i++;
      continue;
    }

    // Horizontal rule
    if (HR_RE.test(line)) {
      blocks.push({ type: "hr" });
      i++;
      continue;
    }

    // GFM Table
    if (line.includes("|") && i + 1 < lines.length && TABLE_SEP_RE.test(lines[i + 1])) {
      const headers = splitTableRow(line);
      const aligns = parseTableAligns(lines[i + 1], headers.length);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
        const cells = splitTableRow(lines[i]);
        rows.push(headers.map((_, colIdx) => cells[colIdx] ?? ""));
        i++;
      }
      blocks.push({ type: "table", headers, aligns, rows });
      continue;
    }

    // Blockquote
    const bqMatch = BLOCKQUOTE_RE.exec(line);
    if (bqMatch) {
      const quoteLines: string[] = [];
      while (i < lines.length) {
        const m = BLOCKQUOTE_RE.exec(lines[i]);
        if (!m) break;
        quoteLines.push(m[1]);
        i++;
      }
      blocks.push({ type: "blockquote", lines: quoteLines });
      continue;
    }

    // Ordered or Unordered List
    const ordMatch = ORDERED_RE.exec(line);
    const unordMatch = !ordMatch ? UNORDERED_RE.exec(line) : null;
    if (ordMatch || unordMatch) {
      const isOrdered = Boolean(ordMatch);
      const baseIndent = (ordMatch ? ordMatch[1] : unordMatch![1]).length;
      const startNum = ordMatch ? parseInt(ordMatch[2], 10) : 1;
      const items: ListItemNode[] = [];

      while (i < lines.length) {
        const cur = lines[i];
        if (!cur.trim()) {
          // Look ahead: keep list continuous only if next non-empty line is same-level list or indented child
          let nextIdx = i + 1;
          while (nextIdx < lines.length && !lines[nextIdx].trim()) nextIdx++;
          if (nextIdx >= lines.length) break;
          const nextOrd = ORDERED_RE.exec(lines[nextIdx]);
          const nextUnord = !nextOrd ? UNORDERED_RE.exec(lines[nextIdx]) : null;
          if (nextOrd && isOrdered && nextOrd[1].length >= baseIndent) {
            i = nextIdx;
            continue;
          }
          if (nextUnord && !isOrdered && nextUnord[1].length >= baseIndent) {
            i = nextIdx;
            continue;
          }
          if (
            (nextOrd && nextOrd[1].length > baseIndent) ||
            (nextUnord && nextUnord[1].length > baseIndent)
          ) {
            i = nextIdx;
            continue;
          }
          break;
        }

        const cOrd = ORDERED_RE.exec(cur);
        const cUnord = !cOrd ? UNORDERED_RE.exec(cur) : null;

        if (cOrd || cUnord) {
          const indent = (cOrd ? cOrd[1] : cUnord![1]).length;
          if (indent > baseIndent && items.length > 0) {
            items[items.length - 1].children.push({
              ordered: Boolean(cOrd),
              num: cOrd ? parseInt(cOrd[2], 10) : undefined,
              text: cOrd ? cOrd[3] : cUnord![2],
            });
            i++;
            continue;
          }
          if (Boolean(cOrd) === isOrdered && indent === baseIndent) {
            items.push({
              num: cOrd ? parseInt(cOrd[2], 10) : undefined,
              text: cOrd ? cOrd[3] : cUnord![2],
              children: [],
            });
            i++;
            continue;
          }
          break;
        }

        // Indented continuation line inside current list item
        const leadingSpaces = cur.length - cur.trimStart().length;
        if (leadingSpaces >= 2 && items.length > 0) {
          const last = items[items.length - 1];
          if (last.children.length > 0) {
            last.children[last.children.length - 1].text += " " + cur.trim();
          } else {
            last.text += " " + cur.trim();
          }
          i++;
          continue;
        }

        break;
      }

      blocks.push({ type: "list", ordered: isOrdered, start: startNum, items });
      continue;
    }

    // Regular paragraph
    const paraLines: string[] = [];
    while (i < lines.length) {
      const cur = lines[i];
      if (
        !cur.trim() ||
        FENCE_OPEN_RE.test(cur) ||
        HEADING_RE.test(cur) ||
        HR_RE.test(cur) ||
        BLOCKQUOTE_RE.test(cur) ||
        ORDERED_RE.test(cur) ||
        UNORDERED_RE.test(cur) ||
        (cur.includes("|") && i + 1 < lines.length && TABLE_SEP_RE.test(lines[i + 1]))
      ) {
        break;
      }
      paraLines.push(cur);
      i++;
    }
    if (paraLines.length > 0) {
      blocks.push({ type: "paragraph", lines: paraLines });
    }
  }

  return blocks;
}

function renderLinesWithBreaks(lines: string[], keyPrefix: string): ReactNode {
  return lines.map((line, idx) => (
    <Fragment key={`${keyPrefix}-ln-${idx}`}>
      {idx > 0 && <br />}
      {renderInline(line, `${keyPrefix}-${idx}`)}
    </Fragment>
  ));
}

/**
 * Animated dots shown while the pacer holds a block of text.
 *
 * The pause between blocks is deliberate, but a motionless screen cannot say
 * so: without a moving indicator, a one-second wait is indistinguishable from
 * a hang. Owning its own interval keeps the animation out of the chat's render
 * path, so the transcript is not re-rendered three times a second.
 */
function HoldingDots() {
  const [frame, setFrame] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setFrame((f) => (f + 1) % 3), 220);
    return () => clearInterval(id);
  }, []);
  return (
    <span className="prose-holding" aria-hidden="true">
      {"·".repeat(frame + 1)}
    </span>
  );
}

export function MarkdownProse({
  content,
  streaming,
  holding = false,
  copy,
}: {
  content: string;
  streaming: boolean;
  holding?: boolean;
  copy: UiCopy;
}) {
  if (!content) {
    return (
      <div className="prose">
        <p className="prose-paragraph prose-waiting">
          {streaming ? copy.chat.waitingFirstToken : ""}
        </p>
      </div>
    );
  }

  const blocks = parseMarkdownBlocks(content);

  return (
    <div className="prose">
      {blocks.map((block, bIdx) => {
        const key = `blk-${bIdx}`;
        switch (block.type) {
          case "heading": {
            const inner = renderInline(block.text, key);
            if (block.level === 1)
              return (
                <h2 key={key} className="prose-h1">
                  {inner}
                </h2>
              );
            if (block.level === 2)
              return (
                <h3 key={key} className="prose-h2">
                  {inner}
                </h3>
              );
            if (block.level === 3)
              return (
                <h4 key={key} className="prose-h3">
                  {inner}
                </h4>
              );
            return (
              <h5 key={key} className="prose-h4">
                {inner}
              </h5>
            );
          }

          case "code":
            return (
              <CodeBlock key={key} lang={block.lang} code={block.code} copy={copy} />
            );

          case "hr":
            return <hr key={key} className="prose-hr" />;

          case "blockquote":
            return (
              <blockquote key={key} className="prose-quote">
                {renderLinesWithBreaks(block.lines, key)}
              </blockquote>
            );

          case "list": {
            const ListTag = block.ordered ? "ol" : "ul";
            return (
              <ListTag
                key={key}
                start={block.ordered ? block.start : undefined}
                className={block.ordered ? "prose-ol" : "prose-ul"}
              >
                {block.items.map((item, iIdx) => {
                  const subIsOrdered = item.children[0]?.ordered ?? false;
                  const SubTag = subIsOrdered ? "ol" : "ul";
                  return (
                    <li
                      key={`${key}-li-${iIdx}`}
                      value={block.ordered && item.num ? item.num : undefined}
                      className="prose-li"
                    >
                      <span>{renderInline(item.text, `${key}-li-${iIdx}`)}</span>
                      {item.children.length > 0 && (
                        <SubTag
                          start={subIsOrdered ? (item.children[0]?.num ?? 1) : undefined}
                          className={
                            subIsOrdered
                              ? "prose-ol prose-sublist"
                              : "prose-ul prose-sublist"
                          }
                        >
                          {item.children.map((sub, sIdx) => (
                            <li key={`${key}-sub-${iIdx}-${sIdx}`} className="prose-li">
                              {renderInline(sub.text, `${key}-sub-${iIdx}-${sIdx}`)}
                            </li>
                          ))}
                        </SubTag>
                      )}
                    </li>
                  );
                })}
              </ListTag>
            );
          }

          case "table":
            return (
              <div key={key} className="prose-table-wrap">
                <table className="prose-table">
                  <thead>
                    <tr>
                      {block.headers.map((h, hIdx) => (
                        <th key={hIdx} style={{ textAlign: block.aligns[hIdx] }}>
                          {renderInline(h, `${key}-th-${hIdx}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rIdx) => (
                      <tr key={rIdx}>
                        {row.map((cell, cIdx) => (
                          <td key={cIdx} style={{ textAlign: block.aligns[cIdx] }}>
                            {renderInline(cell, `${key}-td-${rIdx}-${cIdx}`)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );

          case "paragraph":
            return (
              <p key={key} className="prose-paragraph">
                {renderLinesWithBreaks(block.lines, key)}
              </p>
            );
        }
      })}
      {holding && <HoldingDots />}
    </div>
  );
}
