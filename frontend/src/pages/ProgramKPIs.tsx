import { useEffect, useState } from 'react';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend,
} from 'recharts';
import {
  Gauge, TrendingDown, AlertTriangle, ShieldAlert, CheckCircle2, Activity, Smile,
} from 'lucide-react';
import { apiGet } from '../utils/api';
import type { ProgramSummary, KpiSnapshot } from '../types';
import MetricCard from '../components/MetricCard';
import './ProgramKPIs.css';

const ProgramKPIs = () => {
  const [program, setProgram] = useState<ProgramSummary | null>(null);
  const [kpis, setKpis] = useState<KpiSnapshot[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<ProgramSummary>('/api/cockpit/program'),
      apiGet<KpiSnapshot[]>('/api/cockpit/kpis'),
    ])
      .then(([p, k]) => { setProgram(p); setKpis(k); })
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <div className="page"><div className="lab-error">{error}</div></div>;
  if (!program) return <div className="page"><div className="lab-hint">Loading…</div></div>;

  const kpi = program.latest_kpi;
  const trendData = kpis.map((k) => ({
    date: k.snapshot_date,
    schedule_variance: k.schedule_variance_pct,
    coverage: k.verification_coverage_pct ?? 0,
    csat: (k.customer_sat_score ?? 0) * 10,        // scale 0-10 -> 0-100 for shared axis
    open_risks: k.open_risks,
  }));

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Program Cockpit</div>
        <h1 className="page-title">Program KPIs</h1>
        <div className="page-subtitle">
          {program.program_name} · target {program.target_date}
        </div>
      </div>

      {/* ── Top-line KPI cards ── */}
      <div className="metric-row">
        <MetricCard
          label="Schedule variance"
          value={`${kpi?.schedule_variance_pct.toFixed(1) ?? '—'}%`}
          sub="vs baseline plan"
          accent={kpi && kpi.schedule_variance_pct > 4 ? '#f0a83c' : '#3ddc97'}
          icon={<TrendingDown size={16} />}
        />
        <MetricCard
          label="Done / Active / At risk"
          value={`${program.done} / ${program.on_track} / ${program.at_risk}`}
          sub={`of ${program.milestone_count} milestones`}
          accent="#5b8cff"
          icon={<CheckCircle2 size={16} />}
        />
        <MetricCard
          label="Open risks"
          value={program.open_risks}
          sub={`${program.high_severity_risks} high-severity`}
          accent={program.high_severity_risks > 2 ? '#ef5e7b' : '#f0a83c'}
          icon={<ShieldAlert size={16} />}
        />
        <MetricCard
          label="Verification coverage"
          value={`${kpi?.verification_coverage_pct?.toFixed(0) ?? '—'}%`}
          sub="functional coverage"
          accent="#c084fc"
          icon={<Gauge size={16} />}
        />
        <MetricCard
          label="Customer satisfaction"
          value={kpi?.customer_sat_score?.toFixed(1) ?? '—'}
          sub="lead-customer pulse / 10"
          accent="#3ddc97"
          icon={<Smile size={16} />}
        />
        <MetricCard
          label="Quality from pipeline"
          value={kpi?.avg_output_fidelity != null
            ? kpi.avg_output_fidelity.toFixed(3) : '—'}
          sub="avg INT8 output cosine sim"
          accent="#06b6d4"
          icon={<Activity size={16} />}
        />
      </div>

      {/* ── Trend charts ── */}
      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title">Schedule variance & open risk count · trend</div>
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={trendData} margin={{ top: 4, right: 14, bottom: 4, left: 0 }}>
            <CartesianGrid stroke="#1c1c30" strokeDasharray="3 3" />
            <XAxis dataKey="date" tick={{ fill: '#8b93a7', fontSize: 11 }} />
            <YAxis yAxisId="left" tick={{ fill: '#8b93a7', fontSize: 11 }} label={{ value: 'variance %', angle: -90, position: 'insideLeft', fill: '#8b93a7', fontSize: 11 }} />
            <YAxis yAxisId="right" orientation="right" tick={{ fill: '#8b93a7', fontSize: 11 }} label={{ value: 'risks', angle: 90, position: 'insideRight', fill: '#8b93a7', fontSize: 11 }} />
            <Tooltip
              contentStyle={{ background: '#12121f', border: '1px solid #24243c', borderRadius: 8, fontSize: 12 }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Line yAxisId="left" type="monotone" dataKey="schedule_variance" stroke="#f0a83c" strokeWidth={2} dot={{ r: 4 }} name="Schedule variance %" />
            <Line yAxisId="right" type="monotone" dataKey="open_risks" stroke="#ef5e7b" strokeWidth={2} dot={{ r: 4 }} name="Open risks" />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title">Verification coverage & customer satisfaction · trend</div>
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={trendData} margin={{ top: 4, right: 14, bottom: 4, left: 0 }}>
            <CartesianGrid stroke="#1c1c30" strokeDasharray="3 3" />
            <XAxis dataKey="date" tick={{ fill: '#8b93a7', fontSize: 11 }} />
            <YAxis tick={{ fill: '#8b93a7', fontSize: 11 }} domain={[0, 100]} />
            <Tooltip
              contentStyle={{ background: '#12121f', border: '1px solid #24243c', borderRadius: 8, fontSize: 12 }}
              formatter={(v, key) => key === 'csat' ? [`${(Number(v) / 10).toFixed(1)} / 10`, 'CSAT'] : [`${Number(v).toFixed(1)}%`, 'Coverage']}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Line type="monotone" dataKey="coverage" stroke="#c084fc" strokeWidth={2} dot={{ r: 4 }} name="Verification coverage %" />
            <Line type="monotone" dataKey="csat" stroke="#3ddc97" strokeWidth={2} dot={{ r: 4 }} name="Customer sat (×10)" />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="lab-hint" style={{ marginTop: 12, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
        <AlertTriangle size={13} /> Quality KPIs (output fidelity, NPU utilization) are populated when
        you <strong>promote</strong> a Deployment Lab pipeline run from the Model Lab — the bridge
        between the technical and program halves.
      </div>
    </div>
  );
};

export default ProgramKPIs;
