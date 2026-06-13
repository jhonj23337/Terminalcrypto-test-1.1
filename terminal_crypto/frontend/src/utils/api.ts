// TerminalCrypto · utils/api.ts
export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

export async function fetchSignals(limit = 100) {
  const r = await fetch(`${API_BASE}/signals?limit=${limit}`);
  if (!r.ok) throw new Error('Error fetching signals');
  return (await r.json()).data;
}

export async function fetchSummary() {
  const r = await fetch(`${API_BASE}/dashboard/summary`);
  if (!r.ok) throw new Error('Error fetching summary');
  return (await r.json()).data;
}

export async function fetchDominance() {
  const r = await fetch(`${API_BASE}/market/dominance`);
  if (!r.ok) throw new Error('Error fetching dominance');
  return (await r.json()).data;
}

export async function fetchLiquidity() {
  const r = await fetch(`${API_BASE}/market/liquidity`);
  if (!r.ok) throw new Error('Error fetching liquidity');
  return (await r.json()).data;
}
