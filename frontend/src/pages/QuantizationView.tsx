import { useMemo } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend, Cell,
} from 'recharts';
import { Binary, Zap, Target, Spline, Cpu, Info } from 'lucide-react';
import { useStudio } from '../store';
import { formatBytes } from '../utils/format';
import MetricCard from '../components/MetricCard';
import './QuantizationView.css';

const QuantizationView = () => {
  const { result } = useStudio();

  // Build a side-by-side op-histogram comparison: FP32 graph ops vs INT8 graph ops.
  const histData = useMemo(() => {
    if (!result) return [];
    const fp = result.analysis.op_histogram;
    const int8 = result.quantization.int8_op_histogram;
    const allOps = Array.from(new Set([...Object.keys(fp), ...Object.keys(int8)]));
    return allOps
      .map((op) => ({ op, fp32: fp[op] || 0, int8: int8[op] || 0 }))
      .filter((d) => d.fp32 + d.int8 > 0)
      .sort((a, b) => b.fp32 + b.int8 - (a.fp32 + a.int8))
      .slice(0, 12);
  }, [result]);

  if (!result) {
    return (
      <div className="page">
        <div className="page-header">
          <div className="page-eyebrow">Deployment Lab</div>
          <h1 className="page-title">Quantization</h1>
          <div className="page-subtitle">FP32 vs INT8 — real numbers from ONNX Runtime quantization.</div>
        </div>
        <div className="placeholder">
          <Binary size={40} className="placeholder-icon" />
          <div>No pipeline run loaded yet.</div>
          <div className="lab-hint">
            Head to <strong>Model Lab</strong> and run the pipeline first.
          </div>
        </div>
      </div>
    );
  }

  const q = result.quantization;
  const lat = result.latency;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Deployment Lab</div>
        <h1 className="page-title">Quantization</h1>
        <div className="page-subtitle">
          {result.model_name} — real INT8 quantization via ONNX Runtime, FP32 vs INT8 measured side by side.
        </div>
      </div>

      {q.note && (
        <div className="quant-note">
          <Info size={14} /> <span>{q.note}</span>
        </div>
      )}

      {/* ── Top metric cards ── */}
      <div className="metric-row">
        <MetricCard
          label="Size reduction"
          value={`-${q.size_reduction_pct}%`}
          sub={`${formatBytes(q.fp32_bytes)} → ${formatBytes(q.int8_bytes)}`}
          accent="#5b8cff"
          icon={<Zap size={16} />}
          tag="real"
        />
        <MetricCard
          label="Output cosine similarity"
          value={q.output_cosine_similarity.toFixed(3)}
          sub={`vs FP32, n=${q.eval_samples}`}
          accent="#3ddc97"
          icon={<Target size={16} />}
          tag="real"
        />
        <MetricCard
          label="Relative L2 error"
          value={q.output_relative_l2_error.toFixed(3)}
          sub="‖fp32 − int8‖ / ‖fp32‖"
          accent="#f0a83c"
          icon={<Spline size={16} />}
          tag="real"
        />
        <MetricCard
          label="Quantized ops"
          value={q.quantized_op_count}
          sub="QuantizeLinear / QLinear* / DQ"
          accent="#c084fc"
          icon={<Cpu size={16} />}
          tag="real"
        />
      </div>

      {/* ── CPU reference latency (real) ── */}
      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          CPU reference latency <span className="tag-real">REAL</span>
          <span className="card-hint">
            <Info size={13} />
            ONNX Runtime CPU EP — INT8 isn't necessarily faster on a general-purpose CPU.
            The real speedup comes from dedicated INT8 hardware (the modeled NPU above).
          </span>
        </div>
        <div className="latency-grid">
          <div className="latency-row latency-row-fp32">
            <span className="latency-label">FP32</span>
            <span className="latency-metric"><strong>{lat.fp32.mean_ms.toFixed(2)}</strong> ms mean</span>
            <span className="latency-sub">median {lat.fp32.median_ms.toFixed(2)} · p90 {lat.fp32.p90_ms.toFixed(2)} · n={lat.fp32.runs}</span>
          </div>
          {lat.int8 ? (
            <div className="latency-row latency-row-int8">
              <span className="latency-label">INT8</span>
              <span className="latency-metric"><strong>{lat.int8.mean_ms.toFixed(2)}</strong> ms mean</span>
              <span className="latency-sub">median {lat.int8.median_ms.toFixed(2)} · p90 {lat.int8.p90_ms.toFixed(2)} · n={lat.int8.runs}</span>
            </div>
          ) : (
            <div className="latency-row latency-row-int8">
              <span className="latency-label">INT8</span>
              <span className="latency-sub">(unavailable)</span>
            </div>
          )}
        </div>
      </div>

      {/* ── Op histogram comparison ── */}
      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title">Operator histogram · FP32 vs INT8 graph</div>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={histData} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
            <XAxis dataKey="op" tick={{ fill: '#8b93a7', fontSize: 11 }} angle={-25} textAnchor="end" height={60} interval={0} />
            <YAxis tick={{ fill: '#8b93a7', fontSize: 11 }} allowDecimals={false} />
            <Tooltip
              cursor={{ fill: 'rgba(255,255,255,0.04)' }}
              contentStyle={{ background: '#12121f', border: '1px solid #24243c', borderRadius: 8, fontSize: 12 }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="fp32" name="FP32 graph" fill="#6b7488" radius={[3, 3, 0, 0]}>
              {histData.map((d) => <Cell key={`fp-${d.op}`} fill="#6b7488" />)}
            </Bar>
            <Bar dataKey="int8" name="INT8 graph" fill="#3ddc97" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
        <div className="lab-hint" style={{ marginTop: 8 }}>
          INT8 graph adds <code>QuantizeLinear</code> / <code>DequantizeLinear</code> nodes around
          standard ops (QDQ representation). The compute kernels themselves run at 8-bit precision.
        </div>
      </div>
    </div>
  );
};

export default QuantizationView;
