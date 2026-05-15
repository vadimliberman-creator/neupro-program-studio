import React, { useState } from 'react';
import {
  Cpu, Layers, Binary, CalendarRange, ShieldAlert,
  Gauge, FileText, Activity,
} from 'lucide-react';
import './Sidebar.css';

export type TabId =
  | 'deploymentlab'
  | 'layerprofiler'
  | 'quantization'
  | 'schedule'
  | 'risks'
  | 'kpis'
  | 'report';

interface NavItem {
  id: TabId;
  label: string;
  icon: React.ReactNode;
  badge?: string;
}

interface NavSection {
  title: string;
  color: string;
  items: NavItem[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    title: 'Deployment Lab',
    color: '#5b8cff',
    items: [
      { id: 'deploymentlab', label: 'Model Lab', icon: <Cpu size={17} /> },
      { id: 'layerprofiler', label: 'Layer Profiler', icon: <Layers size={17} /> },
      { id: 'quantization', label: 'Quantization', icon: <Binary size={17} /> },
    ],
  },
  {
    title: 'Program Cockpit',
    color: '#3ddc97',
    items: [
      { id: 'schedule', label: 'Integrated Schedule', icon: <CalendarRange size={17} /> },
      { id: 'risks', label: 'Risk Register', icon: <ShieldAlert size={17} /> },
      { id: 'kpis', label: 'Program KPIs', icon: <Gauge size={17} /> },
      { id: 'report', label: 'Executive Report', icon: <FileText size={17} /> },
    ],
  },
];

interface SidebarProps {
  activeTab: TabId;
  onTabChange: (tab: TabId) => void;
}

const Sidebar: React.FC<SidebarProps> = ({ activeTab, onTabChange }) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleSelect = (id: TabId) => {
    onTabChange(id);
    setMobileOpen(false);
  };

  return (
    <>
      <button
        className="sidebar-hamburger"
        onClick={() => setMobileOpen((o) => !o)}
        aria-label="Toggle navigation"
      >
        {mobileOpen ? '✕' : '☰'}
      </button>

      {mobileOpen && (
        <div className="sidebar-overlay" onClick={() => setMobileOpen(false)} />
      )}

      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-logo">
          <span className="sidebar-logo-icon"><Activity size={22} /></span>
          <div>
            <div className="sidebar-logo-name">NeuPro Program Studio</div>
            <div className="sidebar-logo-sub">Edge-AI NPU · R&amp;D Cockpit</div>
          </div>
        </div>

        <div className="sidebar-status">
          <span className="sidebar-status-dot" />
          Deployment Lab + Program Cockpit
        </div>

        <nav className="sidebar-nav">
          {NAV_SECTIONS.map((section) => (
            <div key={section.title} className="sidebar-section">
              <div
                className="sidebar-section-title"
                style={{ color: section.color }}
              >
                {section.title}
              </div>
              {section.items.map((item) => {
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    id={`nav-${item.id}`}
                    className={`sidebar-item ${isActive ? 'sidebar-item-active' : ''}`}
                    style={
                      isActive
                        ? ({ '--accent': section.color } as React.CSSProperties)
                        : undefined
                    }
                    onClick={() => handleSelect(item.id)}
                  >
                    <span className="sidebar-item-icon">{item.icon}</span>
                    <span className="sidebar-item-label">{item.label}</span>
                    {item.badge && (
                      <span className="sidebar-item-badge">{item.badge}</span>
                    )}
                    {isActive && (
                      <span
                        className="sidebar-item-indicator"
                        style={{ background: section.color }}
                      />
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-footer-row">
            <span>Real ONNX analysis</span>
            <span className="sidebar-footer-dot" />
            <span>Modeled NPU cost</span>
          </div>
          <div className="sidebar-version">Portfolio demo · v0.1</div>
        </div>
      </aside>
    </>
  );
};

export default Sidebar;
