import { useState } from 'react';
import { ChevronDown, ChevronRight, FileText, Bookmark } from 'lucide-react';
import type { SourceCitation } from '../types/chat';
import { Badge } from './ui/badge';
import { Button } from './ui/button';
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from './ui/collapsible';

interface CitationsPanelProps {
  sources: SourceCitation[];
}

export function CitationsPanel({ sources }: CitationsPanelProps) {
  const [isOpen, setIsOpen] = useState(false);

  if (!sources || sources.length === 0) return null;

  return (
    <Collapsible
      open={isOpen}
      onOpenChange={setIsOpen}
      className="mt-3 overflow-hidden rounded-xl border border-border bg-card text-xs"
    >
      <CollapsibleTrigger
        render={
          <Button
            variant="ghost"
            className="h-auto w-full justify-between rounded-none px-3.5 py-2.5 text-muted-foreground"
          />
        }
      >
        <span className="flex items-center gap-2">
          <Bookmark className="h-3.5 w-3.5 text-primary" />
          <span className="font-semibold text-foreground">
            Source citations ({sources.length})
          </span>
        </span>
        {isOpen ? (
          <ChevronDown className="h-4 w-4" />
        ) : (
          <ChevronRight className="h-4 w-4" />
        )}
      </CollapsibleTrigger>

      <CollapsibleContent className="border-t border-border bg-muted/30 p-2">
        {sources.map((source) => (
          <div
            key={`${source.document_id}-${source.chunk_index}`}
            className="flex items-start justify-between gap-3 rounded-lg p-2 hover:bg-muted/50"
          >
            <div className="flex min-w-0 items-start gap-2.5">
              <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <p className="truncate font-medium text-foreground">
                  {source.document_filename}
                </p>
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  Chunk #{source.chunk_index}
                  {source.page_number != null &&
                    ` • Page ${source.page_number}`}
                  {source.section && ` • ${source.section}`}
                </p>
              </div>
            </div>
            <Badge variant="secondary" className="shrink-0 text-[10px]">
              Score: {source.relevance_score.toFixed(4)}
            </Badge>
          </div>
        ))}
      </CollapsibleContent>
    </Collapsible>
  );
}
