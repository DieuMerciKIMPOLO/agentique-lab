import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import EventLog from './EventLog.jsx';

describe('EventLog', () => {
  it('affiche les événements du plus récent au plus ancien', () => {
    render(
      <EventLog
        events={[
          { id: '1', type: 'task.queued', created_at: '2026-12-24T10:00:00Z', correlation_id: 'corr_1' },
          { id: '2', type: 'task.completed', created_at: '2026-12-24T10:01:00Z', correlation_id: 'corr_1' },
        ]}
      />,
    );

    const items = screen.getAllByRole('listitem');
    expect(items[0].textContent).toContain('task.completed');
    expect(screen.getByText('2 événements')).toBeTruthy();
  });

  it('affiche un état vide explicite', () => {
    render(<EventLog events={[]} />);
    expect(screen.getByText(/apparaîtront ici/)).toBeTruthy();
  });
});
