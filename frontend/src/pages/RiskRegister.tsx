import { useEffect, useMemo, useState } from 'react';
import { ShieldAlert, Sparkles } from 'lucide-react';
import { apiGet } from '../utils/api';
import type { Risk } from '../types';
import './RiskRegister.css';

const severityColor = (s: number): string => {
  if (s >= 16) return '#ef4444';
  if (s >= 12) return '#f97316';
  if (s >= 8) return '#f0a83c';
  if (s >= 4) return '#eab308';
  return '#3ddc97';
};

const STATUS_TEXT: Record<string, string> = {
  open: 'open',
  mitigating: 'mitigating',
  closed: 'closed',
};

const RiskRegister = () => {
  const [risks, setRisks] = useState<Risk[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<'severity' | 'created'>('severity');

  useEffect(() => {
    apiGet<Risk[]>('/api/cockpit/risks')
      .then(setRisks)
      .catch((e) => setError(String(e)));
  }, []);

  // Build the 5x5 heatmap: cells[likelihood-1][impact-1] = count
  const heatmap = useMemo(() => {
    const cells: number[][] = Array.from({ length: 5 }, () => Array(5).fill(0));
    for (const r of risks) {
      if (r.status === 'closed') continue;
      const l = Math.min(5, Math.max(1, r.likelihood)) - 1;
      const i = Math.min(5, Math.max(1, r.impact)) - 1;
      cells[l][i] += 1;
    }
    return cells;
  }, [risks]);

  const sorted = useMemo(() => {
    const arr = [...risks];
    if (sortBy === 'severity') arr.sort((a, b) => b.severity - a.severity);
    else arr.sort((a, b) => b.created_at.localeCompare(a.created_at));
    return arr;
  }, [risks, sortBy]);

  if (error) return <div className="page"><div className="lab-error">{error}</div></div>;

  const openRisks = risks.filter((r) => r.status !== 'closed');
  const highSev = openRisks.filter((r) => r.severity >= 12);

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Program Cockpit</div>
        <h1 className="page-title">Risk Register</h1>
        <div className="page-subtitle">
          {openRisks.length} open · {highSev.length} high-severity ·
          {' '}{risks.filter((r) => r.source === 'auto_from_pipeline').length} auto-generated from pipeline runs
        </div>
      </div>

      <div className="risk-grid">
        {/* 5x5 heatmap */}
        <div className="card">
          <div className="card-title">Likelihood × Impact</div>
          <div className="heatmap-wrap">
            <div className="heatmap-axis-y">Likelihood →</div>
            <table className="heatmap">
              <tbody>
                {[5, 4, 3, 2, 1].map((l) => (
                  <tr key={l}>
                    <th className="heatmap-th-y">{l}</th>
                    {[1, 2, 3, 4, 5].map((i) => {
                      const count = heatmap[l - 1][i - 1];
                      const sev = l * i;
                      return (
                        <td
                          key={i}
                          className="heatmap-cell"
                          style={{
                            background: count > 0
                              ? severityColor(sev)
                              : 'var(--bg-elev)',
                            color: count > 0 ? '#08080f' : 'var(--text-faint)',
                            fontWeight: count > 0 ? 800 : 400,
                            opacity: count > 0 ? 1 : 0.5,
                          }}
                          title={`Likelihood ${l} × Impact ${i} = severity ${sev} · ${count} risk${count !== 1 ? 's' : ''}`}
                        >
                          {count > 0 ? count : sev}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr>
                  <th />
                  {[1, 2, 3, 4, 5].map((i) => <th key={i} className="heatmap-th-x">{i}</th>)}
                </tr>
              </tbody>
            </table>
          </div>
          <div className="heatmap-axis-x">Impact →</div>
        </div>

        {/* Severity buckets summary */}
        <div className="card">
          <div className="card-title">Severity buckets</div>
          <div className="sev-buckets">
            {[
              { lo: 16, label: 'Critical (≥16)', color: '#ef4444' },
              { lo: 12, hi: 15, label: 'High (12-15)', color: '#f97316' },
              { lo: 8, hi: 11, label: 'Medium-High (8-11)', color: '#f0a83c' },
              { lo: 4, hi: 7, label: 'Medium (4-7)', color: '#eab308' },
              { lo: 1, hi: 3, label: 'Low (1-3)', color: '#3ddc97' },
            ].map((b) => {
              const n = openRisks.filter(
                (r) => r.severity >= b.lo && (b.hi === undefined || r.severity <= b.hi),
              ).length;
              return (
                <div key={b.label} className="sev-bucket">
                  <span className="sev-bucket-dot" style={{ background: b.color }} />
                  <span className="sev-bucket-label">{b.label}</span>
                  <span className="sev-bucket-count">{n}</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Risk table */}
      <div className="card" style={{ marginTop: 16, padding: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', padding: '14px 18px 6px' }}>
          <div className="card-title" style={{ margin: 0 }}>Open risks</div>
          <div style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
            <button
              className={`risk-sort ${sortBy === 'severity' ? 'risk-sort-active' : ''}`}
              onClick={() => setSortBy('severity')}
            >by severity</button>
            <button
              className={`risk-sort ${sortBy === 'created' ? 'risk-sort-active' : ''}`}
              onClick={() => setSortBy('created')}
            >by date</button>
          </div>
        </div>
        <div className="risk-table-wrap">
          <table className="risk-table">
            <thead>
              <tr>
                <th>Risk</th>
                <th>Discipline</th>
                <th className="num">L</th>
                <th className="num">I</th>
                <th className="num">Sev</th>
                <th>Status</th>
                <th>Owner</th>
                <th>Mitigation</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      {r.source === 'auto_from_pipeline' && (
                        <span title="auto-generated from pipeline run">
                          <Sparkles size={12} className="risk-auto" />
                        </span>
                      )}
                      <span>{r.title}</span>
                    </div>
                  </td>
                  <td>
                    {r.discipline_key && (
                      <span className="risk-discipline">{r.discipline_key}</span>
                    )}
                  </td>
                  <td className="num">{r.likelihood}</td>
                  <td className="num">{r.impact}</td>
                  <td className="num">
                    <span
                      className="sev-pill"
                      style={{ background: severityColor(r.severity) }}
                    >{r.severity}</span>
                  </td>
                  <td>
                    <span className={`risk-status risk-status-${r.status}`}>
                      {STATUS_TEXT[r.status] || r.status}
                    </span>
                  </td>
                  <td className="dim">{r.owner || '—'}</td>
                  <td className="risk-mitigation" title={r.mitigation || ''}>
                    {r.mitigation || <span className="dim">—</span>}
                  </td>
                </tr>
              ))}
              {sorted.length === 0 && (
                <tr><td colSpan={8} className="dim" style={{ textAlign: 'center', padding: 24 }}>
                  <ShieldAlert size={28} style={{ opacity: 0.4 }} />
                  <div>No risks recorded.</div>
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default RiskRegister;
