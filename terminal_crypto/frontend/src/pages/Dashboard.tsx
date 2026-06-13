// TerminalCrypto · pages/Dashboard.tsx
// Dashboard principal — Home con resumen del mercado

import React, { useEffect, useState } from 'react';
import { Signal, DashboardSummary, Dominance } from '../types';
import { API_BASE } from '../utils/api';

const API = API_BASE;

// ── Colores por jerarquía ─────────────────────
const HIERARCHY_COLOR: Record<string, string> = {
  'A+': '#22c55e',  // verde
  'A':  '#3b82f6',  // azul
  'B':  '#f59e0b',  // naranja
  'C':  '#6b7280',  // gris
};

const HIERARCHY_BG: Record<string, string> = {
  'A+': 'rgba(34,197,94,0.15)',
  'A':  'rgba(59,130,246,0.15)',
  'B':  'rgba(245,158,11,0.15)',
  'C':  'rgba(107,114,128,0.15)',
};

// ── Componentes ───────────────────────────────

const StatCard = ({ label, value, sub, color }: any) => (
  <div style={{
    background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: 12, padding: '20px 24px', flex: 1,
  }}>
    <div style={{ color: '#9ca3af', fontSize: 12, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 1 }}>{label}</div>
    <div style={{ color: color || '#f9fafb', fontSize: 28, fontWeight: 700, fontFamily: 'monospace' }}>{value}</div>
    {sub && <div style={{ color: '#6b7280', fontSize: 12, marginTop: 4 }}>{sub}</div>}
  </div>
);

const HierarchyBadge = ({ h }: { h: string }) => (
  <span style={{
    background: HIERARCHY_BG[h] || 'transparent',
    color: HIERARCHY_COLOR[h] || '#9ca3af',
    border: `1px solid ${HIERARCHY_COLOR[h] || '#374151'}`,
    borderRadius: 6, padding: '2px 10px', fontSize: 12, fontWeight: 700, fontFamily: 'monospace',
  }}>{h}</span>
);

const ConvictionBar = ({ score }: { score: number }) => {
  const color = score >= 80 ? '#22c55e' : score >= 60 ? '#3b82f6' : score >= 40 ? '#f59e0b' : '#ef4444';
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{ flex: 1, background: 'rgba(255,255,255,0.08)', borderRadius: 4, height: 6 }}>
        <div style={{ width: `${score}%`, background: color, borderRadius: 4, height: '100%', transition: 'width 0.6s ease' }} />
      </div>
      <span style={{ color, fontFamily: 'monospace', fontWeight: 700, fontSize: 13, minWidth: 36 }}>{score.toFixed(1)}</span>
    </div>
  );
};

const SignalRow = ({ s, onClick }: { s: Signal; onClick: () => void }) => (
  <tr
    onClick={onClick}
    style={{ cursor: 'pointer', borderBottom: '1px solid rgba(255,255,255,0.05)', transition: 'background 0.15s' }}
    onMouseEnter={e => (e.currentTarget.style.background = 'rgba(255,255,255,0.04)')}
    onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
  >
    <td style={{ padding: '12px 16px', fontFamily: 'monospace' }}>
      <div style={{ fontWeight: 700, color: '#f9fafb' }}>{s.symbol}</div>
      <div style={{ color: '#6b7280', fontSize: 11 }}>#{s.rank}</div>
    </td>
    <td style={{ padding: '12px 8px' }}><HierarchyBadge h={s.hierarchy} /></td>
    <td style={{ padding: '12px 8px', width: 160 }}><ConvictionBar score={s.conviction} /></td>
    <td style={{ padding: '12px 8px' }}>
      <span style={{
        color: s.signal_type === 'buy' ? '#22c55e' : '#ef4444',
        fontWeight: 700, fontFamily: 'monospace', fontSize: 12,
        background: s.signal_type === 'buy' ? 'rgba(34,197,94,0.12)' : 'rgba(239,68,68,0.12)',
        padding: '2px 8px', borderRadius: 4,
      }}>{s.signal_type.toUpperCase()}</span>
    </td>
    <td style={{ padding: '12px 8px', color: '#9ca3af', fontSize: 12 }}>
      {s.narrative}{s.is_trending ? ' 🔥' : ''}
    </td>
    <td style={{ padding: '12px 8px', color: '#6b7280', fontSize: 11 }}>{s.timeframe}</td>
    <td style={{ padding: '12px 16px', color: '#f9fafb', fontFamily: 'monospace', fontSize: 12 }}>
      ${s.price < 1 ? s.price.toFixed(5) : s.price.toFixed(2)}
    </td>
  </tr>
);

const SignalModal = ({ signal, onClose }: { signal: Signal; onClose: () => void }) => {
  const bd = signal.score_breakdown;
  const bars = [
    { label: 'VMC Core',       val: bd.vmc_base,         max: 75 },
    { label: 'Divergencias',   val: bd.divergence_bonus, max: 10 },
    { label: 'Volumen',        val: bd.volume_bonus,     max: 5  },
    { label: 'Open Interest',  val: bd.oi_bonus,         max: 5  },
    { label: 'Funding Rate',   val: bd.funding_bonus,    max: 5  },
    { label: 'Dominancias',    val: bd.dominance_bonus,  max: 5  },
    { label: 'Narrativa',      val: bd.narrative_bonus,  max: 5  },
  ];
  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000,
    }} onClick={onClose}>
      <div style={{
        background: '#111827', border: '1px solid rgba(255,255,255,0.12)',
        borderRadius: 16, padding: 32, minWidth: 440, maxWidth: 520,
      }} onClick={e => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 24 }}>
          <div>
            <span style={{ fontSize: 22, fontWeight: 800, color: '#f9fafb', fontFamily: 'monospace' }}>{signal.symbol}</span>
            <span style={{ marginLeft: 12 }}><HierarchyBadge h={signal.hierarchy} /></span>
          </div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: '#6b7280', cursor: 'pointer', fontSize: 20 }}>×</button>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 24 }}>
          {[
            ['Tipo', signal.signal_type.toUpperCase(), signal.signal_type === 'buy' ? '#22c55e' : '#ef4444'],
            ['Precio', `$${signal.price < 1 ? signal.price.toFixed(5) : signal.price.toFixed(2)}`, '#f9fafb'],
            ['Divergencia', signal.divergence, '#a78bfa'],
            ['Narrativa', signal.narrative, '#38bdf8'],
            ['WT2', signal.wt2.toFixed(2), signal.wt2 < -53 ? '#22c55e' : '#f9fafb'],
            ['MFI', signal.mfi.toFixed(2), '#f9fafb'],
          ].map(([k, v, c]) => (
            <div key={k as string} style={{ background: 'rgba(255,255,255,0.04)', borderRadius: 8, padding: '10px 14px' }}>
              <div style={{ color: '#6b7280', fontSize: 11, marginBottom: 3 }}>{k}</div>
              <div style={{ color: c as string, fontFamily: 'monospace', fontWeight: 600 }}>{v}</div>
            </div>
          ))}
        </div>

        <div style={{ color: '#9ca3af', fontSize: 12, marginBottom: 12 }}>CONVICTION SCORE BREAKDOWN</div>
        {bars.map(b => (
          <div key={b.label} style={{ marginBottom: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, fontSize: 12 }}>
              <span style={{ color: '#9ca3af' }}>{b.label}</span>
              <span style={{ color: '#f9fafb', fontFamily: 'monospace' }}>{b.val.toFixed(1)} / {b.max}</span>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.08)', borderRadius: 4, height: 5 }}>
              <div style={{
                width: `${(b.val / b.max) * 100}%`, maxWidth: '100%',
                background: b.val > b.max * 0.7 ? '#22c55e' : '#3b82f6',
                borderRadius: 4, height: '100%'
              }} />
            </div>
          </div>
        ))}
        <div style={{ marginTop: 16, padding: '10px 14px', background: 'rgba(59,130,246,0.1)', borderRadius: 8, border: '1px solid rgba(59,130,246,0.3)' }}>
          <span style={{ color: '#93c5fd', fontSize: 12 }}>TOTAL: </span>
          <span style={{ color: '#3b82f6', fontFamily: 'monospace', fontWeight: 700, fontSize: 18 }}>{signal.conviction.toFixed(1)}/100</span>
        </div>
      </div>
    </div>
  );
};

// ── Dashboard principal ───────────────────────

export default function Dashboard() {
  const [signals,   setSignals]   = useState<Signal[]>([]);
  const [summary,   setSummary]   = useState<DashboardSummary | null>(null);
  const [dominance, setDominance] = useState<Dominance | null>(null);
  const [selected,  setSelected]  = useState<Signal | null>(null);
  const [loading,   setLoading]   = useState(true);
  const [filter,    setFilter]    = useState<string>('all');
  const [search,    setSearch]    = useState('');
  const [tab,       setTab]       = useState<'top200' | 'emerging'>('top200');

  const fetchData = async () => {
    setLoading(true);
    try {
      const [sigRes, sumRes, domRes] = await Promise.all([
        fetch(`${API}/signals?limit=100`),
        fetch(`${API}/dashboard/summary`),
        fetch(`${API}/market/dominance`),
      ]);
      if (sigRes.ok) { const d = await sigRes.json(); setSignals(d.data || []); }
      if (sumRes.ok) { const d = await sumRes.json(); setSummary(d.data); }
      if (domRes.ok) { const d = await domRes.json(); setDominance(d.data); }
    } catch { /* API no disponible — modo demo */ }
    setLoading(false);
  };

  useEffect(() => { fetchData(); }, []);

  const filtered = signals.filter(s => {
    const matchTab    = tab === 'top200' ? s.rank <= 200 : s.rank > 200;
    const matchFilter = filter === 'all' || s.hierarchy === filter;
    const matchSearch = search === '' || s.symbol.toLowerCase().includes(search.toLowerCase());
    return matchTab && matchFilter && matchSearch;
  });

  const phaseColor = (phase: string) => {
    if (phase?.includes('altseason')) return '#22c55e';
    if (phase?.includes('btc_season')) return '#f59e0b';
    if (phase?.includes('stablecoin')) return '#ef4444';
    return '#9ca3af';
  };

  return (
    <div style={{ minHeight: '100vh', background: '#0a0e1a', color: '#f9fafb', fontFamily: 'Inter, system-ui, sans-serif' }}>

      {/* Header */}
      <div style={{ borderBottom: '1px solid rgba(255,255,255,0.08)', padding: '16px 32px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ fontSize: 20, fontWeight: 800, fontFamily: 'monospace', color: '#3b82f6' }}>TERMINAL</span>
          <span style={{ fontSize: 20, fontWeight: 800, fontFamily: 'monospace', color: '#f9fafb' }}>CRYPTO</span>
          <span style={{ background: 'rgba(59,130,246,0.2)', color: '#3b82f6', fontSize: 10, padding: '2px 8px', borderRadius: 4, fontFamily: 'monospace' }}>VMC CIPHER B</span>
        </div>
        <div style={{ display: 'flex', gap: 16, alignItems: 'center' }}>
          {dominance && (
            <>
              <span style={{ fontSize: 12, color: '#9ca3af' }}>BTC.D <strong style={{ color: '#f59e0b' }}>{dominance.btc_dominance.toFixed(1)}%</strong></span>
              <span style={{ fontSize: 12, color: '#9ca3af' }}>ETH.D <strong style={{ color: '#a78bfa' }}>{dominance.eth_dominance.toFixed(1)}%</strong></span>
              <span style={{ fontSize: 12, color: '#9ca3af' }}>ALT <strong style={{ color: phaseColor(dominance.phase) }}>{dominance.altseason_index.toFixed(0)}/100</strong></span>
            </>
          )}
          <button onClick={fetchData} style={{ background: 'rgba(59,130,246,0.2)', border: '1px solid rgba(59,130,246,0.4)', color: '#3b82f6', borderRadius: 8, padding: '6px 14px', cursor: 'pointer', fontSize: 12 }}>
            ↻ Actualizar
          </button>
        </div>
      </div>

      <div style={{ padding: '24px 32px' }}>

        {/* Stats */}
        <div style={{ display: 'flex', gap: 16, marginBottom: 24 }}>
          <StatCard label="Señales Activas"  value={summary?.total_signals ?? signals.length} sub="VMC Cipher B" />
          <StatCard label="Jerarquía A+"     value={summary?.signals_aplus ?? 0} color="#22c55e" sub="1D + 1W + 1M" />
          <StatCard label="Jerarquía A"      value={summary?.signals_a ?? 0}     color="#3b82f6" sub="1D + 1W" />
          <StatCard label="Jerarquía B"      value={summary?.signals_b ?? 0}     color="#f59e0b" sub="Solo 1D" />
          {dominance && (
            <StatCard
              label="Fase de Mercado"
              value={dominance.phase.replace('_', ' ').toUpperCase().slice(0,12)}
              color={phaseColor(dominance.phase)}
              sub={`OTHERSBTC: ${dominance.othersbtc.toFixed(3)}`}
            />
          )}
        </div>

        {/* Contexto de mercado */}
        {dominance?.interpretation && (
          <div style={{ background: 'rgba(59,130,246,0.08)', border: '1px solid rgba(59,130,246,0.2)', borderRadius: 10, padding: '12px 20px', marginBottom: 24, fontSize: 13, color: '#93c5fd', lineHeight: 1.6 }}>
            💡 {dominance.interpretation}
          </div>
        )}

        {/* Tabs + filtros */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <div style={{ display: 'flex', gap: 0 }}>
            {(['top200', 'emerging'] as const).map(t => (
              <button key={t} onClick={() => setTab(t)} style={{
                background: tab === t ? 'rgba(59,130,246,0.2)' : 'transparent',
                border: '1px solid rgba(59,130,246,0.3)', color: tab === t ? '#3b82f6' : '#6b7280',
                padding: '8px 18px', cursor: 'pointer', fontSize: 13, fontWeight: 600,
                borderRadius: t === 'top200' ? '8px 0 0 8px' : '0 8px 8px 0',
              }}>
                {t === 'top200' ? '🏆 Top 200' : '🚀 Emerging'}
              </button>
            ))}
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <input
              value={search} onChange={e => setSearch(e.target.value)}
              placeholder="Buscar símbolo..."
              style={{ background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.1)', color: '#f9fafb', borderRadius: 8, padding: '7px 14px', fontSize: 13, outline: 'none', width: 160 }}
            />
            {['all', 'A+', 'A', 'B'].map(f => (
              <button key={f} onClick={() => setFilter(f)} style={{
                background: filter === f ? HIERARCHY_BG[f] || 'rgba(255,255,255,0.1)' : 'transparent',
                border: `1px solid ${filter === f ? (HIERARCHY_COLOR[f] || '#374151') : 'rgba(255,255,255,0.1)'}`,
                color: filter === f ? (HIERARCHY_COLOR[f] || '#f9fafb') : '#9ca3af',
                borderRadius: 7, padding: '6px 14px', cursor: 'pointer', fontSize: 12, fontWeight: 600,
              }}>{f === 'all' ? 'Todas' : f}</button>
            ))}
          </div>
        </div>

        {/* Tabla de señales */}
        <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)', borderRadius: 12, overflow: 'hidden' }}>
          {loading ? (
            <div style={{ padding: 40, textAlign: 'center', color: '#6b7280' }}>
              <div style={{ fontSize: 32, marginBottom: 12 }}>⟳</div>
              Escaneando mercado con VMC Cipher B...
            </div>
          ) : filtered.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: '#6b7280' }}>
              <div style={{ fontSize: 32, marginBottom: 12 }}>📊</div>
              {signals.length === 0 ? 'Ejecuta python main.py top200 para cargar señales' : 'Sin señales con los filtros actuales'}
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: 'rgba(255,255,255,0.04)', fontSize: 11, textTransform: 'uppercase', letterSpacing: 1, color: '#6b7280' }}>
                  {['Activo', 'Nivel', 'Conviction', 'Señal', 'Narrativa', 'TF', 'Precio'].map(h => (
                    <th key={h} style={{ padding: '10px 16px', textAlign: 'left', fontWeight: 600 }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(s => (
                  <SignalRow key={s.symbol} s={s} onClick={() => setSelected(s)} />
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div style={{ marginTop: 12, color: '#374151', fontSize: 11, textAlign: 'right' }}>
          {filtered.length} señal{filtered.length !== 1 ? 'es' : ''} · Haz clic en una fila para ver el desglose completo
        </div>
      </div>

      {selected && <SignalModal signal={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
