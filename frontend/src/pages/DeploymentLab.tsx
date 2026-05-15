import { useEffect, useRef, useState } from 'react';
import {
  Cpu, Play, Layers, Calculator, Boxes, Gauge, Zap, Timer,
  AlertCircle, ArrowRight, Send, Check, Sparkles,
} from 'lucide-react';
import { apiGet, apiPost } from '../utils/api';
import { formatCount, formatBytes, formatMicros } from '../utils/format';
import { useStudio } from '../store';
import type { ModelSpec, NPUProfile, PipelineJob } from '../types';
import MetricCard from '../components/MetricCard';
import Stepper from '../components/Stepper';
import type { Step } from '../components/Stepper';
import './DeploymentLab.css';

const PIPELINE_STEPS: Step[] = [
  { key: 'load', label: 'Load model', match: 'loading' },
  { key: 'graph', label: 'Parse ONNX graph', match: 'parsing' },
  { key: 'quant', label: 'Quantize INT8', match: 'quantizing' },
  { key: 'latency', label: 'CPU latency', match: 'measuring' },
  { key: 'profile', label: 'Per-node profile', match: 'profiling' },
  { key: 'cost', label: 'NPU cost model', match: 'running npu' },
];

const DeploymentLab = () => {
  const {
    result, setResult,
    jobId, setJobId,
    promoted, setPromoted,
    selectedModelId, setSelectedModelId,
    selectedProfileId, setSelectedProfileId,
  } = useStudio();
  const [models, setModels] = useState<ModelSpec[]>([]);
  const [profiles, setProfiles] = useState<NPUProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [job, setJob] = useState<PipelineJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [promoting, setPromoting] = useState(false);
  const [promoteResult, setPromoteResult] = useState<{ auto_risks: { id: number; title: string; severity: number }[] } | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<{ models: ModelSpec[] }>('/api/pipeline/models'),
      apiGet<{ profiles: NPUProfile[] }>('/api/pipeline/npu-profiles'),
    ])
      .then(([m, p]) => {
        setModels(m.models);
        setProfiles(p.profiles);
        if (!selectedModelId && m.models.length) setSelectedModelId(m.models[0].id);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, [selectedModelId, setSelectedModelId]);

  const runPipeline = async () => {
    if (!selectedModelId) return;
    setError(null);
    setJob(null);
    setPromoted(false);
    setPromoteResult(null);
    try {
      const { job_id } = await apiPost<{ job_id: string }>('/api/pipeline/run', {
        model_id: selectedModelId,
        npu_profile_id: selectedProfileId,
      });
      setJobId(job_id);
      if (pollRef.current) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        try {
          const j = await apiGet<PipelineJob>(`/api/pipeline/status/${job_id}`);
          setJob(j);
          if (j.status === 'done' || j.status === 'error') {
            if (pollRef.current) window.clearInterval(pollRef.current);
            if (j.status === 'done' && j.result) setResult(j.result);
            if (j.status === 'error') setError(j.error || 'Pipeline failed');
          }
        } catch (e) {
          if (pollRef.current) window.clearInterval(pollRef.current);
          setError(String(e));
        }
      }, 900);
    } catch (e) {
      setError(String(e));
    }
  };

  const promoteToCockpit = async () => {
    if (!jobId) return;
    setPromoting(true);
    try {
      const data = await apiPost<typeof promoteResult>(`/api/cockpit/promote/${jobId}`);
      setPromoteResult(data);
      setPromoted(true);
    } catch (e) {
      setError(String(e));
    } finally {
      setPromoting(false);
    }
  };

  const running = job !== null && (job.status === 'queued' || job.status === 'running');
  const selected = models.find((m) => m.id === selectedModelId);
  const showResult = result && result.model_id === selectedModelId && !running;

  const cf = showResult ? result!.cost_fp32 : null;
  const ci = showResult ? result!.cost_int8 : null;
  const speedup = cf && ci && ci.total_latency_us > 0
    ? cf.total_latency_us / ci.total_latency_us : 0;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Deployment Lab</div>
        <h1 className="page-title">Model Lab</h1>
        <div className="page-subtitle">
          Pick a neural network and an NPU profile, then run the full pipeline:
          <strong> real ONNX graph analysis → real INT8 quantization → modeled NPU cost</strong>.
        </div>
      </div>

      {/* ── Model picker ── */}
      <div className="lab-section-title">1 · Model Zoo</div>
      {loading ? (
        <div className="lab-hint">Loading…</div>
      ) : (
        <div className="model-grid">
          {models.map((m) => (
            <button
              key={m.id}
              className={`model-card ${m.id === selectedModelId ? 'model-card-active' : ''}`}
              onClick={() => setSelectedModelId(m.id)}
            >
              <div className="model-card-head">
                <Cpu size={18} />
                <span className="model-card-name">{m.name}</span>
                <span className="model-card-family">{m.family}</span>
              </div>
              <div className="model-card-desc">{m.description}</div>
              <div className="model-card-meta">
                <span>Input {m.input_shape.join('×')}</span>
                <span className={m.onnx_available ? 'dot-ok' : 'dot-warn'}>
                  {m.onnx_available ? 'ONNX bundled' : 'generates on run'}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* ── NPU profile picker ── */}
      <div className="lab-section-title" style={{ marginTop: 22 }}>
        2 · Target NPU profile <span className="tag-modeled">MODELED</span>
      </div>
      <div className="model-grid">
        {profiles.map((p) => (
          <button
            key={p.id}
            className={`model-card ${p.id === selectedProfileId ? 'model-card-active' : ''}`}
            onClick={() => setSelectedProfileId(p.id)}
          >
            <div className="model-card-head">
              <Gauge size={18} />
              <span className="model-card-name">{p.name}</span>
            </div>
            <div className="model-card-desc">{p.description}</div>
            <div className="profile-specs">
              <span>{formatCount(p.mac_array, 0)} MACs/cyc</span>
              <span>{p.clock_mhz} MHz</span>
              <span>{p.sram_kb / 1024} MB SRAM</span>
              <span>{p.dram_bw_gbps} GB/s</span>
            </div>
          </button>
        ))}
      </div>

      {/* ── Run bar ── */}
      {selected && (
        <div className="lab-runbar">
          <div className="lab-runbar-info">
            <span className="lab-runbar-label">Pipeline</span>
            <span className="lab-runbar-model">{selected.name}</span>
            <ArrowRight size={14} className="dim-icon" />
            <span className="lab-runbar-task">
              {profiles.find((p) => p.id === selectedProfileId)?.name}
            </span>
          </div>
          <button className="run-btn" onClick={runPipeline} disabled={running}>
            <Play size={15} />
            {running ? 'Running…' : 'Run Full Pipeline'}
          </button>
        </div>
      )}

      {/* ── Live stepper ── */}
      {job && (
        <div style={{ marginTop: 14 }}>
          <Stepper steps={PIPELINE_STEPS} phase={job.phase} status={job.status} />
        </div>
      )}

      {error && (
        <div className="lab-error">
          <AlertCircle size={16} /> {error}
        </div>
      )}

      {/* ── Results ── */}
      {showResult && cf && ci && (
        <>
          <div className="lab-section-title" style={{ marginTop: 26 }}>
            Graph analysis <span className="tag-real">REAL</span>
          </div>
          <div className="metric-row">
            <MetricCard label="Layers" value={result!.analysis.layer_count}
              sub={`opset ${result!.analysis.opset}`} accent="#5b8cff"
              icon={<Layers size={16} />} tag="real" />
            <MetricCard label="Total MACs" value={formatCount(result!.analysis.total_macs)}
              sub={`${formatCount(result!.analysis.total_flops)} FLOPs`} accent="#c084fc"
              icon={<Calculator size={16} />} tag="real" />
            <MetricCard label="Parameters" value={formatCount(result!.analysis.total_params)}
              sub={formatBytes(result!.analysis.total_weight_bytes) + ' FP32 weights'}
              accent="#3ddc97" icon={<Boxes size={16} />} tag="real" />
            <MetricCard label="INT8 size cut"
              value={`-${result!.quantization.size_reduction_pct}%`}
              sub={`${formatBytes(result!.quantization.fp32_bytes)} → ${formatBytes(result!.quantization.int8_bytes)}`}
              accent="#f0a83c" icon={<Zap size={16} />} tag="real" />
          </div>

          <div className="lab-section-title" style={{ marginTop: 20 }}>
            NPU cost model — {cf.profile.name} <span className="tag-modeled">MODELED</span>
          </div>
          <div className="cost-compare">
            <div className="cost-col cost-col-fp32">
              <div className="cost-col-head">FP32 baseline</div>
              <div className="cost-col-metric">
                <Timer size={15} /> {formatMicros(cf.total_latency_us)}
              </div>
              <div className="cost-col-rows">
                <span>Utilization</span><span>{(cf.avg_utilization * 100).toFixed(1)}%</span>
                <span>Effective TOPS</span><span>{cf.effective_tops.toFixed(2)}</span>
                <span>Energy / inference</span><span>{cf.total_energy_uj.toFixed(1)} µJ</span>
                <span>Compute / memory bound</span>
                <span>{cf.compute_bound_layers} / {cf.memory_bound_layers}</span>
              </div>
            </div>
            <div className="cost-arrow">
              <div className="cost-speedup">{speedup.toFixed(2)}×</div>
              <div className="cost-speedup-label">modeled speedup</div>
              <ArrowRight size={20} />
            </div>
            <div className="cost-col cost-col-int8">
              <div className="cost-col-head">INT8 quantized</div>
              <div className="cost-col-metric">
                <Timer size={15} /> {formatMicros(ci.total_latency_us)}
              </div>
              <div className="cost-col-rows">
                <span>Utilization</span><span>{(ci.avg_utilization * 100).toFixed(1)}%</span>
                <span>Effective TOPS</span><span>{ci.effective_tops.toFixed(2)}</span>
                <span>Energy / inference</span><span>{ci.total_energy_uj.toFixed(1)} µJ</span>
                <span>Compute / memory bound</span>
                <span>{ci.compute_bound_layers} / {ci.memory_bound_layers}</span>
              </div>
            </div>
          </div>

          {/* ── The bridge: promote to Program Cockpit ── */}
          <div className="promote-card">
            <div className="promote-info">
              <div className="promote-eyebrow">The bridge</div>
              <div className="promote-title">Promote this run to the Program Cockpit</div>
              <div className="promote-desc">
                Persist this run, refresh the program quality KPIs from its real numbers,
                and auto-generate candidate risks for any threshold breaches.
              </div>
            </div>
            <button
              className={`promote-btn ${promoted ? 'promote-btn-done' : ''}`}
              onClick={promoteToCockpit}
              disabled={promoting || !jobId}
            >
              {promoted ? <><Check size={15} /> Promoted</>
                : promoting ? 'Promoting…'
                  : <><Send size={15} /> Promote to Cockpit</>}
            </button>
          </div>

          {promoteResult && promoteResult.auto_risks.length > 0 && (
            <div className="auto-risks">
              <div className="auto-risks-title">
                <Sparkles size={14} /> {promoteResult.auto_risks.length} auto-generated risk{promoteResult.auto_risks.length !== 1 ? 's' : ''}
              </div>
              {promoteResult.auto_risks.map((r) => (
                <div key={r.id} className="auto-risk-item">
                  <span className="auto-risk-sev">sev {r.severity}</span>
                  {r.title}
                </div>
              ))}
              <div className="lab-hint" style={{ marginTop: 8 }}>
                See <strong>Risk Register</strong> to triage; <strong>Program KPIs</strong>
                for the refreshed quality metrics.
              </div>
            </div>
          )}

          <div className="lab-hint" style={{ marginTop: 14, display: 'flex', gap: 6, alignItems: 'center' }}>
            Explore the <strong>Layer Profiler</strong> for the per-layer roofline and timeline,
            or <strong>Quantization</strong> for the full FP32 vs INT8 breakdown.
            <ArrowRight size={14} />
          </div>
        </>
      )}
    </div>
  );
};

export default DeploymentLab;
