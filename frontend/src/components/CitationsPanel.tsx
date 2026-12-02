import { useState } from 'react';
import { ChevronDown, ChevronRight, FileText, Bookmark } from 'lucide-react';
import type { SourceCitation } from '../types/chat';

interface CitationsPanelProps {
  sources: SourceCitation[];
}

export function CitationsPanel({ sources }: CitationsPanelProps) {
  const [isOpen, setIsOpen] = useState(false);

  if (!sources || sources.length === 0) return null;

  return (
    <div className="mt-3 overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 text-xs">
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
        className="flex w-full items-center justify-between px-3.5 py-2.5 text-slate-300 hover:bg-slate-800/50"
      >
        <div className="flex items-center gap-2">
          <Bookmark className="h-3.5 w-3.5 text-emerald-400" />
          <span className="font-semibold text-slate-200">
            Source Citations ({sources.length})
          </span>
        </div>
        {isOpen ? (
          <ChevronDown className="h-4 w-4 text-slate-500" />
        ) : (
          <ChevronRight className="h-4 w-4 text-slate-500" />
        )}
      </button>

      {isOpen && (
        <div className="divide-y divide-slate-800/60 border-t border-slate-800 bg-slate-950/40 p-2">
          {sources.map((source) => (
            <div
              key={`${source.document_id}-${source.chunk_index}`}
              className="flex items-start justify-between rounded-lg p-2 hover:bg-slate-900/40"
            >
              <div className="flex items-start gap-2.5">
                <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                <div>
                  <p className="font-medium text-slate-200">
                    {source.document_filename}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Chunk #{source.chunk_index}
                    {source.page_number != null &&
                      ` • Page ${source.page_number}`}
                    {source.section && ` • ${source.section}`}
                  </p>
                </div>
              </div>
              <span className="rounded bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400 ring-1 ring-emerald-500/20">
                Score: {source.relevance_score.toFixed(4)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
