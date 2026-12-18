import React from 'react';

/*
 * Small dependency-free Markdown renderer for model answers and table previews.
 * Supports headings, paragraphs, lists, tables, blockquotes, fenced code, bold,
 * italic, inline code, http(s) links and verified [S#] citation chips.
 */

const INLINE_RE = /(\[S(\d+)\]|\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|\*([^*\n]+)\*)/g;
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;

function renderInline(text, options, keyPrefix = 'i') {
  const nodes = [];
  let cursor = 0;
  let index = 0;
  const pattern = new RegExp(INLINE_RE.source, 'g');
  let match;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) nodes.push(text.slice(cursor, match.index));
    const key = `${keyPrefix}-${index++}`;

    if (match[2] !== undefined) {
      const id = `S${match[2]}`;
      const allowed = options.allowed;
      if (allowed && !allowed.has(id)) {
        nodes.push(match[0]);
      } else {
        nodes.push(
          <button
            type="button"
            key={key}
            className="inline-flex items-center justify-center align-baseline mx-0.5 px-1.5 py-px border border-[#dcd6ff] rounded-md bg-[#efedff] text-[#5344e8] font-mono text-[10px] font-medium leading-[1.4] cursor-pointer transition-colors hover:bg-[#5344e8] hover:border-[#5344e8] hover:text-white"
            onClick={() => options.onCitationClick?.(id)}
            title={`Open evidence ${id}`}
          >
            {id}
          </button>
        );
      }
    } else if (match[3] !== undefined) {
      nodes.push(<strong key={key}>{renderInline(match[3], options, key)}</strong>);
    } else if (match[4] !== undefined) {
      nodes.push(<code key={key} className="px-[5px] py-px rounded-md bg-[#f1effb] text-[#4336b8] font-mono text-[0.86em]">{match[4]}</code>);
    } else if (match[5] !== undefined) {
      nodes.push(
        <a key={key} href={match[6]} target="_blank" rel="noreferrer noopener" className="text-[#5344e8] underline underline-offset-2">
          {match[5]}
        </a>
      );
    } else if (match[7] !== undefined) {
      nodes.push(<em key={key}>{match[7]}</em>);
    }
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}

function splitTableRow(line) {
  let row = line.trim();
  if (row.startsWith('|')) row = row.slice(1);
  if (row.endsWith('|') && !row.endsWith('\\|')) row = row.slice(0, -1);
  const cells = [];
  let current = '';
  for (let i = 0; i < row.length; i += 1) {
    const char = row[i];
    if (char === '\\' && row[i + 1] === '|') {
      current += '|';
      i += 1;
    } else if (char === '|') {
      cells.push(current.trim());
      current = '';
    } else {
      current += char;
    }
  }
  cells.push(current.trim());
  return cells;
}

function isTableStart(lines, index) {
  return (
    lines[index]?.includes('|') &&
    index + 1 < lines.length &&
    TABLE_SEPARATOR.test(lines[index + 1]) &&
    lines[index + 1].includes('-')
  );
}

function isBlockStart(lines, index) {
  const line = lines[index];
  return (
    !line.trim() ||
    /^#{1,4}\s+/.test(line) ||
    /^```/.test(line.trim()) ||
    /^\s*>/.test(line) ||
    /^\s*([-*+])\s+/.test(line) ||
    /^\s*\d+[.)]\s+/.test(line) ||
    /^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line) ||
    isTableStart(lines, index)
  );
}

function parseBlocks(source) {
  const lines = (source || '').replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }

    const fence = line.trim().match(/^```(\w+)?/);
    if (fence) {
      const code = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        code.push(lines[i]);
        i += 1;
      }
      i += 1;
      blocks.push({ type: 'code', lang: fence[1] || '', text: code.join('\n') });
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2].trim() });
      i += 1;
      continue;
    }

    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push({ type: 'hr' });
      i += 1;
      continue;
    }

    if (isTableStart(lines, i)) {
      const header = splitTableRow(lines[i]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: 'table', header, rows });
      continue;
    }

    if (/^\s*>/.test(line)) {
      const quote = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) {
        quote.push(lines[i].replace(/^\s*>\s?/, ''));
        i += 1;
      }
      blocks.push({ type: 'quote', text: quote.join(' ') });
      continue;
    }

    if (/^\s*[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
        i += 1;
      }
      blocks.push({ type: 'ul', items });
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const start = Number.parseInt(line.trim(), 10) || 1;
      const items = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ''));
        i += 1;
      }
      blocks.push({ type: 'ol', items, start });
      continue;
    }

    const paragraph = [line.trim()];
    i += 1;
    while (i < lines.length && !isBlockStart(lines, i)) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ type: 'p', text: paragraph.join(' ') });
  }
  return blocks;
}

export default function MarkdownContent({ content, onCitationClick, citationIds }) {
  const options = {
    onCitationClick,
    allowed: citationIds ? new Set(citationIds) : null,
  };
  const blocks = parseBlocks(content);

  return (
    <div className="text-[14.2px] leading-[1.72] text-[#212a3d] break-words">
      {blocks.map((block, index) => {
        const key = `b-${index}`;
        switch (block.type) {
          case 'heading': {
            const Tag = `h${block.level}`;
            const size = block.level === 1 ? 'text-[19px]' : block.level === 2 ? 'text-[16.5px]' : 'text-[14.8px]';
            return <Tag key={key} className={`mt-[17px] mb-[7px] font-bold leading-[1.35] tracking-[-0.015em] text-[#131c30] ${size}`}>{renderInline(block.text, options, key)}</Tag>;
          }
          case 'code':
            return (
              <pre key={key} className="my-[10px] px-[14px] py-3 rounded-xl bg-[#0f172a] text-[#e7eaf3] overflow-x-auto">
                <code className="p-0 bg-transparent text-inherit">{block.text}</code>
              </pre>
            );
          case 'hr':
            return <hr key={key} className="my-[10px] border-[#d9d5ca]" />;
          case 'table':
            return (
              <table key={key} className="block w-full max-w-full overflow-x-auto border-collapse my-3 text-[12.8px] leading-[1.5]">
                <thead>
                  <tr>
                    {block.header.map((cell, cellIndex) => (
                      <th key={cellIndex} className="px-[10px] py-[7px] border border-light-outline-variant bg-light-surface-container-low font-bold text-[#1b2438] text-left align-top whitespace-nowrap">{renderInline(cell, options, `${key}-h${cellIndex}`)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr key={rowIndex} className={rowIndex % 2 === 1 ? 'bg-[#fbfaf8]' : ''}>
                      {block.header.map((_, cellIndex) => (
                        <td key={cellIndex} className="px-[10px] py-[7px] border border-light-outline-variant text-left align-top whitespace-nowrap">{renderInline(row[cellIndex] || '', options, `${key}-r${rowIndex}c${cellIndex}`)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            );
          case 'quote':
            return <blockquote key={key} className="my-[10px] py-0.5 pl-3 border-l-[3px] border-[#c5bdff] text-[#4d5666]">{renderInline(block.text, options, key)}</blockquote>;
          case 'ul':
            return (
              <ul key={key} className="my-[7px] mb-3 pl-5 list-disc">
                {block.items.map((item, itemIndex) => (
                  <li key={itemIndex} className="my-1 marker:text-[#8a82da]">{renderInline(item, options, `${key}-${itemIndex}`)}</li>
                ))}
              </ul>
            );
          case 'ol':
            return (
              <ol key={key} start={block.start} className="my-[7px] mb-3 pl-5">
                {block.items.map((item, itemIndex) => (
                  <li key={itemIndex} className="my-1 marker:text-[#8a82da]">{renderInline(item, options, `${key}-${itemIndex}`)}</li>
                ))}
              </ol>
            );
          default:
            return <p key={key} className="mb-[10px] mt-0">{renderInline(block.text, options, key)}</p>;
        }
      })}
    </div>
  );
}
