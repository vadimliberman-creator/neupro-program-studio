import { useState } from 'react';
import { StudioProvider } from './store';
import Sidebar from './components/Sidebar';
import type { TabId } from './components/Sidebar';
import DeploymentLab from './pages/DeploymentLab';
import LayerProfiler from './pages/LayerProfiler';
import QuantizationView from './pages/QuantizationView';
import ProgramSchedule from './pages/ProgramSchedule';
import RiskRegister from './pages/RiskRegister';
import ProgramKPIs from './pages/ProgramKPIs';
import ExecutiveReport from './pages/ExecutiveReport';
import './App.css';

function App() {
  const [activeTab, setActiveTab] = useState<TabId>('deploymentlab');

  const renderPage = () => {
    switch (activeTab) {
      case 'deploymentlab': return <DeploymentLab />;
      case 'layerprofiler': return <LayerProfiler />;
      case 'quantization': return <QuantizationView />;
      case 'schedule': return <ProgramSchedule />;
      case 'risks': return <RiskRegister />;
      case 'kpis': return <ProgramKPIs />;
      case 'report': return <ExecutiveReport />;
      default: return <DeploymentLab />;
    }
  };

  return (
    <StudioProvider>
      <div className="app-layout">
        <Sidebar activeTab={activeTab} onTabChange={setActiveTab} />
        <main className="app-main">{renderPage()}</main>
      </div>
    </StudioProvider>
  );
}

export default App;
