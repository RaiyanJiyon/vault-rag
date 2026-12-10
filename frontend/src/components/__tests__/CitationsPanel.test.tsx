import { describe, it, expect } from 'vitest';
import { render, screen, within } from '@testing-library/react';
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

  it('shows citation details from the filename chip', async () => {
    const user = userEvent.setup();
    render(<CitationsPanel sources={mockSources} />);

    const sourceChip = screen.getByRole('button', {
      name: /hr_policy_2026\.docx, 1 cited passage/i,
    });
    expect(
      screen.queryByRole('region', {
        name: /Citation details for hr_policy_2026\.docx/i,
      })
    ).not.toBeInTheDocument();

    await user.click(sourceChip);

    const details = screen.getByRole('region', {
      name: /Citation details for hr_policy_2026\.docx/i,
    });
    expect(
      within(details).getByText('hr_policy_2026.docx')
    ).toBeInTheDocument();
    expect(within(details).getByText('Page 2')).toBeInTheDocument();
    expect(within(details).getByText('Leave Entitlements')).toBeInTheDocument();
  });
});
