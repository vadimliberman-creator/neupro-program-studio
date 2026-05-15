import React from 'react';
import { Construction } from 'lucide-react';

interface PlaceholderProps {
  eyebrow: string;
  title: string;
  subtitle: string;
  phase: string;
}

/** Phase 0 stand-in for pages that get built out in later phases. */
const Placeholder: React.FC<PlaceholderProps> = ({ eyebrow, title, subtitle, phase }) => (
  <div className="page">
    <div className="page-header">
      <div className="page-eyebrow">{eyebrow}</div>
      <h1 className="page-title">{title}</h1>
      <div className="page-subtitle">{subtitle}</div>
    </div>
    <div className="placeholder">
      <Construction size={40} className="placeholder-icon" />
      <div className="placeholder-phase">{phase}</div>
      <div>This view is scaffolded and will be built out next.</div>
    </div>
  </div>
);

export default Placeholder;
