import { useState } from 'react';
import { FileText, X } from 'lucide-react';
import type { SourceCitation } from '../types/chat';
import './CitationsPanel.css';

interface CitationsPanelProps {
  sources: SourceCitation[];
}

export function CitationsPanel({ sources }: CitationsPanelProps) {
  const [openDocumentId, setOpenDocumentId] = useState<string | null>(null);

  if (!sources || sources.length === 0) return null;

  const documents = Array.from(
    sources.reduce((groups, source) => {
      const existing = groups.get(source.document_id);
      if (existing) {
        existing.push(source);
      } else {
        groups.set(source.document_id, [source]);
      }
      return groups;
    }, new Map<string, SourceCitation[]>())
  );
  const activeDocument = documents.find(([id]) => id === openDocumentId);

  return (
    <div className="citation-sources">
      <div className="citation-source-chips" aria-label="Sources used">
        {documents.map(([documentId, documentSources]) => {
          const isOpen = openDocumentId === documentId;
          const filename = documentSources[0].document_filename;

          return (
            <button
              key={documentId}
              type="button"
              className="citation-source-chip"
              aria-expanded={isOpen}
              aria-label={`${filename}, ${documentSources.length} cited ${documentSources.length === 1 ? 'passage' : 'passages'}`}
              title={filename}
              onClick={() => setOpenDocumentId(isOpen ? null : documentId)}
            >
              {filename}
            </button>
          );
        })}
      </div>

      {activeDocument && (
        <section
          className="citation-source-details"
          aria-label={`Citation details for ${activeDocument[1][0].document_filename}`}
        >
          <header className="citation-source-details-header">
            <span className="citation-source-file-icon" aria-hidden="true">
              <FileText />
            </span>
            <span className="citation-source-filename">
              {activeDocument[1][0].document_filename}
            </span>
            <button
              type="button"
              className="citation-source-close"
              aria-label="Close citation details"
              onClick={() => setOpenDocumentId(null)}
            >
              <X aria-hidden="true" />
            </button>
          </header>
          <p className="citation-source-count">
            {activeDocument[1].length} cited{' '}
            {activeDocument[1].length === 1 ? 'passage' : 'passages'}
          </p>
          <ul className="citation-source-locations">
            {activeDocument[1].map((source) => (
              <li key={`${source.document_id}-${source.chunk_index}`}>
                {source.page_number != null && (
                  <span>Page {source.page_number}</span>
                )}
                {source.section && <span>{source.section}</span>}
                {source.page_number == null && !source.section && (
                  <span>Chunk #{source.chunk_index}</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
