import { useEffect, useMemo, useState } from 'react';
import { CalendarRange, AlertTriangle, CheckCircle2, Loader2, Clock, AlertOctagon } from 'lucide-react';
import { apiGet } from '../utils/api';
import type { Discipline, Milestone, ProgramSummary } from '../types';
import './ProgramSchedule.css';

const TODAY = '2026-05-15'; // demo "now"

const STATUS_ICON = {
  done: <CheckCircle2 size={11} />,
  in_progress: <Loader2 size={11} />,
  at_risk: <AlertTriangle size={11} />,
  blocked: <AlertOctagon size={11} />,
  not_started: <Clock size={11} />,
};

const ProgramSchedule = () => {
  const [disciplines, setDisciplines] = useState<Discipline[]>([]);
  const [milestones, setMilestones] = useState<Milestone[]>([]);
  const [program, setProgram] = useState<ProgramSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<Discipline[]>('/api/cockpit/disciplines'),
      apiGet<Milestone[]>('/api/cockpit/milestones'),
      apiGet<ProgramSummary>('/api/cockpit/program'),
    ])
      .then(([d, m, p]) => { setDisciplines(d); setMilestones(m); setProgram(p); })
      .catch((e) => setError(String(e)));
  }, []);

  // ── Time range and month tick marks ──────────────────────────────────
  const range = useMemo(() => {
    if (!milestones.length) return null;
    const starts = milestones.map((m) => new Date(m.start_date).getTime());
    const ends = milestones.map((m) => new Date(m.end_date).getTime());
    const minMs = Math.min(...starts);
    const maxMs = Math.max(...ends);
    const span = maxMs - minMs;
    return { minMs, maxMs, span };
  }, [milestones]);

  const months = useMemo(() => {
    if (!range) return [];
    const out: { ms: number; label: string }[] = [];
    const start = new Date(range.minMs);
    start.setDate(1);
    let cur = new Date(start);
    while (cur.getTime() <= range.maxMs) {
      out.push({
        ms: cur.getTime(),
        label: cur.toLocaleDateString('en-US', { month: 'short', year: '2-digit' }),
      });
      cur = new Date(cur.getFullYear(), cur.getMonth() + 1, 1);
    }
    return out;
  }, [range]);

  const todayPct = useMemo(() => {
    if (!range) return 0;
    return ((new Date(TODAY).getTime() - range.minMs) / range.span) * 100;
  }, [range]);

  if (error) {
    return <div className="page"><div className="lab-error">{error}</div></div>;
  }

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Program Cockpit</div>
        <h1 className="page-title">Integrated Schedule</h1>
        {program && (
          <div className="page-subtitle">
            <strong>{program.program_name}</strong> · target {program.target_date} ·
            {' '}{program.done} done · {program.on_track} active · {program.at_risk} at risk
            · {program.open_risks} open risks
          </div>
        )}
      </div>

      <div className="schedule-card">
        {/* Month axis */}
        <div className="schedule-header">
          <div className="schedule-lane-label" />
          <div className="schedule-lane-track">
            {months.map((m) => {
              if (!range) return null;
              const left = ((m.ms - range.minMs) / range.span) * 100;
              return (
                <div key={m.ms} className="month-tick" style={{ left: `${left}%` }}>
                  <div className="month-tick-line" />
                  <div className="month-tick-label">{m.label}</div>
                </div>
              );
            })}
            {range && (
              <div className="today-marker" style={{ left: `${todayPct}%` }}>
                <div className="today-marker-line" />
                <div className="today-marker-label">today</div>
              </div>
            )}
          </div>
        </div>

        {/* One lane per discipline */}
        {disciplines.map((d) => {
          const lane = milestones.filter((m) => m.discipline_id === d.id);
          return (
            <div key={d.id} className="schedule-lane">
              <div className="schedule-lane-label">
                <span className="schedule-lane-color" style={{ background: d.color }} />
                {d.name}
              </div>
              <div className="schedule-lane-track">
                {range && lane.map((ms) => {
                  const startMs = new Date(ms.start_date).getTime();
                  const endMs = new Date(ms.end_date).getTime();
                  const left = ((startMs - range.minMs) / range.span) * 100;
                  const width = Math.max(1.2, ((endMs - startMs) / range.span) * 100);
                  return (
                    <div
                      key={ms.id}
                      className={`milestone-bar ms-${ms.status}`}
                      style={{
                        left: `${left}%`,
                        width: `${width}%`,
                        '--lane-color': d.color,
                      } as React.CSSProperties}
                      title={`${ms.name}\n${ms.start_date} → ${ms.end_date}\n${ms.status} · ${ms.percent_complete}%${ms.owner ? '\nowner: ' + ms.owner : ''}${ms.notes ? '\n' + ms.notes : ''}`}
                    >
                      <div
                        className="milestone-progress"
                        style={{ width: `${ms.percent_complete}%` }}
                      />
                      <span className="milestone-status-icon">
                        {STATUS_ICON[ms.status]}
                      </span>
                      <span className="milestone-label">{ms.name}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* Status legend */}
      <div className="schedule-legend">
        <span className="legend-item"><CheckCircle2 size={12} /> done</span>
        <span className="legend-item"><Loader2 size={12} /> in progress</span>
        <span className="legend-item legend-warn"><AlertTriangle size={12} /> at risk</span>
        <span className="legend-item legend-block"><AlertOctagon size={12} /> blocked</span>
        <span className="legend-item legend-pending"><Clock size={12} /> not started</span>
        <span className="lab-hint" style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <CalendarRange size={14} /> hover bars for owner / notes
        </span>
      </div>
    </div>
  );
};

export default ProgramSchedule;
