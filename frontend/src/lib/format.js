export function statusLabel(status) {
  const labels = {
    queued: 'En file',
    running: 'En cours',
    completed: 'Terminée',
    failed: 'Échec',
    cancelled: 'Annulée',
    awaiting_approval: 'Approbation requise',
    approved: 'Approuvé',
    rejected: 'Rejeté',
  };
  return labels[status] || status || 'Inconnu';
}

export function percent(value) {
  return `${Math.round(Number(value || 0) * 100)} %`;
}
