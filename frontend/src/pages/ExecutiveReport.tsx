import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeSanitize from 'rehype-sanitize';
import { FileText, Download, Sparkles, AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';
import { apiGet, apiPost, apiDownloadBlob } from '../utils/api';
import './ExecutiveReport.css';

interface AiStatus { configured: boolean; model: string }
interface ReportInfo { report_id: string; ai_narrative_included: boolean; download_url: string }

const ExecutiveReport = () => {
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [includeAi, setIncludeAi] = useState(true);
  const [report, setReport] = useState<ReportInfo | null>(null);
  const [genLoading, setGenLoading] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiMarkdown, setAiMarkdown] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<AiStatus>('/api/ai/status').then(setAiStatus).catch(() => setAiStatus(null));
  }, []);

  const generatePdf = async () => {
    setGenLoading(true);
    setError(null);
    try {
      const ai = includeAi && aiStatus?.configured;
      const r = await apiPost<ReportInfo>(`/api/reports/status?include_ai=${ai}`);
      setReport(r);
    } catch (e) {
      setError(String(e));
    } finally {
      setGenLoading(false);
    }
  };

  const downloadPdf = async () => {
    if (!report) return;
    try {
      const blob = await apiDownloadBlob(report.download_url);
      const a = document.createElement('a');
      a.href = blob;
      a.download = 'NeuPro-X_Program_Status.pdf';
      a.click();
      setTimeout(() => URL.revokeObjectURL(blob), 1000);
    } catch (e) {
      setError(String(e));
    }
  };

  const runRiskAnalyst = async () => {
    setAiLoading(true);
    setError(null);
    try {
      const { markdown } = await apiPost<{ markdown: string }>('/api/ai/risk-analyst');
      setAiMarkdown(markdown);
    } catch (e) {
      setError(String(e));
    } finally {
      setAiLoading(false);
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Program Cockpit</div>
        <h1 className="page-title">Executive Report</h1>
        <div className="page-subtitle">
          Generate the program status PDF or run the AI Program Risk Analyst over the live cockpit.
        </div>
      </div>

      {/* ── AI status banner ── */}
      <div className={`ai-status ${aiStatus?.configured ? 'ai-status-ok' : 'ai-status-off'}`}>
        {aiStatus?.configured ? (
          <><CheckCircle2 size={15} /> AI analysts ready · model <code>{aiStatus.model}</code></>
        ) : (
          <><AlertCircle size={15} />
            AI analysts disabled — set <code>ANTHROPIC_API_KEY</code> in <code>.env</code> to enable.
            Everything else (PDF, KPIs, schedule, risk register) works without it.</>
        )}
      </div>

      <div className="report-grid">
        {/* PDF generation */}
        <div className="report-card">
          <div className="report-card-icon"><FileText size={26} /></div>
          <div className="report-card-title">Executive Status PDF</div>
          <div className="report-card-desc">
            One-page-per-section PDF: KPI table, milestone status (color-coded by state),
            severity-sorted risk register, recent promoted pipeline runs, and an optional AI
            narrative.
          </div>
          <label className="report-toggle">
            <input
              type="checkbox"
              checked={includeAi}
              onChange={(e) => setIncludeAi(e.target.checked)}
              disabled={!aiStatus?.configured}
            />
            <span>Include AI Risk Analyst narrative {!aiStatus?.configured && '(needs API key)'}</span>
          </label>
          <div className="report-actions">
            <button className="btn-primary" onClick={generatePdf} disabled={genLoading}>
              {genLoading ? <><Loader2 size={14} className="spin" /> Generating…</> : <><FileText size={14} /> Generate PDF</>}
            </button>
            {report && (
              <button className="btn-secondary" onClick={downloadPdf}>
                <Download size={14} /> Download
              </button>
            )}
          </div>
          {report && (
            <div className="report-status">
              <CheckCircle2 size={13} /> Generated · AI narrative {report.ai_narrative_included ? 'included' : 'skipped'}
            </div>
          )}
        </div>

        {/* AI Risk Analyst inline */}
        <div className="report-card">
          <div className="report-card-icon" style={{ color: 'var(--accent-3)' }}>
            <Sparkles size={26} />
          </div>
          <div className="report-card-title">AI Program Risk Analyst</div>
          <div className="report-card-desc">
            Wears three hats — <em>Schedule Analyst</em>, <em>Technical Quality Analyst</em>,
            <em> Customer Risk Analyst</em> — over the live cockpit data and outputs a synthesized
            markdown assessment with a prioritized action list.
          </div>
          <div className="report-actions">
            <button
              className="btn-primary btn-ai"
              onClick={runRiskAnalyst}
              disabled={aiLoading || !aiStatus?.configured}
            >
              {aiLoading ? <><Loader2 size={14} className="spin" /> Analyzing…</> : <><Sparkles size={14} /> Run Risk Analyst</>}
            </button>
          </div>
        </div>
      </div>

      {error && <div className="lab-error" style={{ marginTop: 16 }}><AlertCircle size={15} /> {error}</div>}

      {/* AI markdown panel */}
      {aiMarkdown && (
        <div className="ai-markdown card" style={{ marginTop: 16 }}>
          <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Sparkles size={15} style={{ color: 'var(--accent-3)' }} />
            AI Program Risk Analyst · output
          </div>
          <div className="markdown-body">
            <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]}>
              {aiMarkdown}
            </ReactMarkdown>
          </div>
        </div>
      )}
    </div>
  );
};

export default ExecutiveReport;
