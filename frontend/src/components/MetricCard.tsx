import React from 'react';
import './MetricCard.css';

interface MetricCardProps {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  accent?: string;
  icon?: React.ReactNode;
  tag?: 'real' | 'modeled';
}

/** Compact KPI / stat card used across the Deployment Lab and Program Cockpit. */
const MetricCard: React.FC<MetricCardProps> = ({
  label, value, sub, accent = 'var(--accent)', icon, tag,
}) => (
  <div className="metric-card" style={{ borderTopColor: accent }}>
    <div className="metric-card-top">
      <span className="metric-card-label">{label}</span>
      {icon && <span className="metric-card-icon" style={{ color: accent }}>{icon}</span>}
    </div>
    <div className="metric-card-value">{value}</div>
    {sub && <div className="metric-card-sub">{sub}</div>}
    {tag && (
      <span className={`metric-card-tag metric-card-tag-${tag}`}>
        {tag === 'real' ? 'REAL' : 'MODELED'}
      </span>
    )}
  </div>
);

export default MetricCard;
