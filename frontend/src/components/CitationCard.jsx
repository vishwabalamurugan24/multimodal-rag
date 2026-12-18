import { ArrowUpRight } from 'lucide-react';
import { chunkMeta } from '../utils.js';

export default function CitationCard({ citation, onClick, compact = false }) {
  const meta = chunkMeta(citation.chunk_type);
  const Icon = meta.icon;
  const pageLabel = citation.page_number ? `Page ${citation.page_number}` : 'Document-wide';

  return (
    <button
      type="button"
      className={`flex items-start gap-gutter-sm w-full text-left cursor-pointer transition-all duration-state-change rounded-lg border border-light-outline-variant bg-light-surface-container-lowest hover:-translate-y-px hover:border-light-primary hover:shadow-md ${compact ? 'p-gutter-sm rounded-md' : 'p-[10px_11px] rounded-[14px]'}`}
      onClick={() => onClick?.(citation)}
      title={`Open ${citation.filename}, ${pageLabel.toLowerCase()}`}
    >
      <span className={`grid place-items-center shrink-0 rounded-lg bg-light-on-surface text-light-surface font-mono font-medium ${compact ? 'w-[26px] h-[26px] text-[9.6px] rounded-md' : 'w-7 h-7 text-[10px] rounded-[9px]'}`}>
        {citation.id}
      </span>
      <span className="flex-1 min-w-0 flex flex-col gap-gutter-xs">
        <span className="flex items-center gap-gutter-xs">
          <span className="flex-1 min-w-0 truncate text-[12.2px] font-bold text-light-on-surface">{citation.filename}</span>
          <span className="shrink-0 grid place-items-center text-light-on-surface-variant"><ArrowUpRight size={13} /></span>
        </span>
        {!compact && <span className="line-clamp-2 text-[11.8px] leading-relaxed text-light-on-surface-variant">{citation.snippet}</span>}
        <span className="flex items-center flex-wrap gap-gutter-xs text-[10.6px] text-light-on-surface-variant">
          <span className="inline-flex items-center gap-1 font-bold text-light-primary">
            <Icon size={12} />
            {meta.label}
          </span>
          <span className="text-light-outline-variant">·</span>
          <span>{pageLabel}</span>
        </span>
      </span>
    </button>
  );
}