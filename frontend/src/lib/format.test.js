import { describe, expect, it } from 'vitest';
import { percent, statusLabel } from './format.js';

describe('format', () => {
  it('traduit les statuts connus', () => {
    expect(statusLabel('running')).toBe('En cours');
    expect(statusLabel('awaiting_approval')).toBe('Approbation requise');
    expect(statusLabel('cancelled')).toBe('Annulée');
  });

  it('garde un statut inconnu et gère les valeurs absentes', () => {
    expect(statusLabel('custom')).toBe('custom');
    expect(statusLabel('')).toBe('Inconnu');
    expect(statusLabel(undefined)).toBe('Inconnu');
  });

  it('formate un pourcentage', () => {
    expect(percent(0.92)).toBe('92 %');
    expect(percent(0)).toBe('0 %');
    expect(percent(undefined)).toBe('0 %');
  });
});
