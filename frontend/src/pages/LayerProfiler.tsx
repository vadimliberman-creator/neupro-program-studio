import { useMemo, useState } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
  ScatterChart, Scatter, ZAxis, ReferenceLine,
} from 'recharts';
import { Layers, Info } from 'lucide-react';
import { useStudio } from '../store';
import { formatCount, formatBytes, formatMicros, shortName } from '../utils/format';
import type { LayerCost } from '../types';
import './LayerProfiler.css';

type Precision = 'fp32' | 'int8';

const COLOR_COMPUTE = '#3ddc97';
const COLOR_MEMORY = '#f0a83c';

const LayerProfiler = () => {
  const { result } = useStudio();
  const [precision, setPrecision] = useState<Precision>('int8');
  const [opFilter, setOpFilter] = useState<string>('all');

  const cost = result
    ? (precision === 'fp32' ? result.cost_fp32 : result.cost_int8)
    : null;

  const opTypes = useMemo(
    () => (cost ? Array.from(new Set(cost.layers.filter((l) => l.macs > 0).map((l) => l.op_type))) : []),
    [cost],
  );

  const layers = useMemo<LayerCost[]>(() => {
    if (!cost) return [];
    return cost.layers.filter((l) => {
      if (l.macs === 0) return false;     // hide pure data-movement layers
      if (opFilter !== 'all' && l.op_type !== opFilter) return false;
      return true;
    });
  }, [cost, opFilter]);

  if (!result || !cost) {
    return (
      <div className="page">
        <div className="page-header">
          <div className="page-eyebrow">Deployment Lab</div>
          <h1 className="page-title">Layer Profiler</h1>
          <div className="page-subtitle">Per-layer modeled execution on the target NPU.</div>
        </div>
        <div className="placeholder">
          <Layers size={40} className="placeholder-icon" />
          <div>No pipeline run loaded yet.</div>
          <div className="lab-hint">
            Head to <strong>Model Lab</strong> and run the pipeline first.
          </div>
        </div>
      </div>
    );
  }

  const timelineData = layers.map((l) => ({
    index: l.index,
    latency: l.latency_us,
    bound: l.bound,
    op: l.op_type,
    name: l.name,
  }));

  const rooflineData = layers.map((l) => ({
    intensity: Math.max(0.1, l.arithmetic_intensity),
    util: l.mac_utilization * 100,
    bound: l.bound,
    name: l.name,
    op: l.op_type,
    latency: l.latency_us,
  }));

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-eyebrow">Deployment Lab</div>
        <h1 className="page-title">Layer Profiler</h1>
        <div className="page-subtitle">
          {result.model_name} on <strong>{cost.profile.name}</strong> — {layers.length} compute layers,
          {' '}{formatMicros(cost.total_latency_us)} total, util {(cost.avg_utilization * 100).toFixed(1)}%.
        </div>
      </div>

      {/* ── Controls ── */}
      <div className="profiler-controls">
        <div className="precision-toggle">
          <button
            className={`precision-btn ${precision === 'fp32' ? 'precision-active' : ''}`}
            onClick={() => setPrecision('fp32')}
          >FP32</button>
          <button
            className={`precision-btn ${precision === 'int8' ? 'precision-active' : ''}`}
            onClick={() => setPrecision('int8')}
          >INT8</button>
        </div>
        <label className="profiler-control">
          <span>Operator</span>
          <select value={opFilter} onChange={(e) => setOpFilter(e.target.value)}>
            <option value="all">All ({cost.layers.filter((l) => l.macs > 0).length})</option>
            {opTypes.map((op) => (
              <option key={op} value={op}>{op}</option>
            ))}
          </select>
        </label>
        <span className="profiler-legend">
          <span className="legend-dot" style={{ background: COLOR_COMPUTE }} /> compute-bound
          <span className="legend-dot" style={{ background: COLOR_MEMORY, marginLeft: 14 }} /> memory-bound
        </span>
        <span className="profiler-count">{layers.length} layers</span>
      </div>

      {/* ── Execution timeline ── */}
      <div className="card" style={{ marginTop: 14 }}>
        <div className="card-title">
          Modeled execution timeline · latency per layer
          <span className="tag-modeled" style={{ marginLeft: 8 }}>MODELED</span>
        </div>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={timelineData} margin={{ top: 4, right: 8, bottom: 4, left: 8 }}>
            <XAxis dataKey="index" tick={{ fill: '#8b93a7', fontSize: 10 }} interval="preserveStartEnd" />
            <YAxis tick={{ fill: '#8b93a7', fontSize: 10 }} tickFormatter={(v) => `${v}µs`} />
            <Tooltip
              cursor={{ fill: 'rgba(255,255,255,0.04)' }}
              contentStyle={{ background: '#12121f', border: '1px solid #24243c', borderRadius: 8, fontSize: 12 }}
              formatter={(v) => [`${Number(v).toFixed(2)} µs`, 'Latency']}
              labelFormatter={(i) => {
                const d = timelineData.find((c) => c.index === Number(i));
                return d ? `#${i} · ${d.op} · ${d.bound}-bound` : `#${i}`;
              }}
            />
            <Bar dataKey="latency" radius={[2, 2, 0, 0]}>
              {timelineData.map((d) => (
                <Cell key={d.index} fill={d.bound === 'compute' ? COLOR_COMPUTE : COLOR_MEMORY} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* ── Roofline ── */}
      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          Roofline · arithmetic intensity vs utilization
          <span className="tag-modeled">MODELED</span>
          <span className="card-hint">
            <Info size={13} /> Layers in the upper region run near the MAC array's peak; those
            in the lower-left are starved by DRAM bandwidth.
          </span>
        </div>
        <ResponsiveContainer width="100%" height={300}>
          <ScatterChart margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
            <XAxis
              dataKey="intensity"
              type="number"
              scale="log"
              domain={[0.5, 'auto']}
              tick={{ fill: '#8b93a7', fontSize: 11 }}
              label={{ value: 'Arithmetic intensity (MACs / byte)', position: 'insideBottom', offset: -8, fill: '#8b93a7', fontSize: 11 }}
            />
            <YAxis
              dataKey="util"
              type="number"
              domain={[0, 100]}
              tick={{ fill: '#8b93a7', fontSize: 11 }}
              label={{ value: 'Utilization (%)', angle: -90, position: 'insideLeft', fill: '#8b93a7', fontSize: 11 }}
            />
            <ZAxis dataKey="latency" range={[40, 320]} />
            <ReferenceLine y={100} stroke="#5b8cff" strokeDasharray="4 4"
              label={{ value: 'peak MAC array', fill: '#5b8cff', fontSize: 10, position: 'insideTopRight' }} />
            <Tooltip
              cursor={{ strokeDasharray: '3 3' }}
              contentStyle={{ background: '#12121f', border: '1px solid #24243c', borderRadius: 8, fontSize: 12 }}
              formatter={(_, key, props) => {
                if (key === 'intensity') return [(props.payload.intensity).toFixed(1) + ' MACs/B', 'Intensity'];
                if (key === 'util') return [(props.payload.util).toFixed(1) + '%', 'Utilization'];
                return null;
              }}
              labelFormatter={() => ''}
            />
            <Scatter name="compute-bound"
              data={rooflineData.filter((d) => d.bound === 'compute')}
              fill={COLOR_COMPUTE} fillOpacity={0.75} />
            <Scatter name="memory-bound"
              data={rooflineData.filter((d) => d.bound === 'memory')}
              fill={COLOR_MEMORY} fillOpacity={0.75} />
          </ScatterChart>
        </ResponsiveContainer>
      </div>

      {/* ── Per-layer table ── */}
      <div className="card" style={{ marginTop: 16, padding: 0 }}>
        <div className="layer-table-wrap">
          <table className="layer-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Op</th>
                <th>Layer</th>
                <th className="num">MACs</th>
                <th className="num">DRAM bytes</th>
                <th className="num">Latency</th>
                <th className="num">Util</th>
                <th>Bound</th>
              </tr>
            </thead>
            <tbody>
              {layers.map((l) => (
                <tr key={l.index}>
                  <td className="dim">{l.index}</td>
                  <td>
                    <span className="op-pill">{l.op_type}{l.is_depthwise ? ' (dw)' : ''}</span>
                  </td>
                  <td className="layer-name" title={l.name}>{shortName(l.name, 38)}</td>
                  <td className="num strong">{formatCount(l.macs)}</td>
                  <td className="num">{formatBytes(l.dram_bytes)}</td>
                  <td className="num strong">{formatMicros(l.latency_us)}</td>
                  <td className="num">{(l.mac_utilization * 100).toFixed(1)}%</td>
                  <td>
                    <span
                      className="bound-pill"
                      style={{ background: l.bound === 'compute' ? COLOR_COMPUTE : COLOR_MEMORY }}
                    >{l.bound}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default LayerProfiler;
