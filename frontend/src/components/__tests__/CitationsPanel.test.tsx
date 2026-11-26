import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { CitationsPanel } from '../CitationsPanel';
import type { SourceCitation } from '../../types/chat';

const mockSources: SourceCitation[] = [
  {
    document_id: 'doc-1',
    document_filename: 'hr_policy_2026.docx',
    chunk_index: 4,
    page_number: 2,
    section: 'Leave Entitlements',
    relevance_score: 0.0325,
  },
];

describe('CitationsPanel', () => {
  it('renders nothing when sources array is empty', () => {
    const { container } = render(<CitationsPanel sources={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it('toggles source citation details when clicked', async () => {
    const user = userEvent.setup();
    render(<CitationsPanel sources={mockSources} />);

    const toggleButton = screen.getByRole('button', {
      name: /Source Citations \(1\)/i,
    });
    expect(screen.queryByText('hr_policy_2026.docx')).not.toBeInTheDocument();

    await user.click(toggleButton);

    expect(screen.getByText('hr_policy_2026.docx')).toBeInTheDocument();
    expect(screen.getByText(/Chunk #4/)).toBeInTheDocument();
    expect(screen.getByText(/Page 2/)).toBeInTheDocument();
    expect(screen.getByText(/Leave Entitlements/)).toBeInTheDocument();
    expect(screen.getByText(/Score: 0.0325/)).toBeInTheDocument();
  });
});
