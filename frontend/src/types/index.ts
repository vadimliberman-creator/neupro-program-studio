// Shared types mirroring the backend pydantic / dataclass schemas.

export interface ModelSpec {
  id: string;
  name: string;
  family: string;
  task: string;
  input_shape: number[];
  description: string;
  torchvision_ctor: string;
  onnx_available: boolean;
}

export interface LayerStat {
  index: number;
  name: string;
  op_type: string;
  input_shapes: number[][];
  output_shape: number[];
  macs: number;
  flops: number;
  param_count: number;
  weight_bytes: number;
  activation_bytes: number;
  output_bytes: number;
  inputs: string[];
  outputs: string[];
  attributes: Record<string, unknown>;
}

export interface GraphAnalysis {
  model_id: string;
  model_name: string;
  opset: number;
  layer_count: number;
  total_macs: number;
  total_flops: number;
  total_params: number;
  total_weight_bytes: number;
  total_activation_bytes: number;
  op_histogram: Record<string, number>;
  layers: LayerStat[];
  edges: [number, number][];
}

// --- NPU cost model (modeled) ---

export interface NPUProfile {
  id: string;
  name: string;
  mac_array: number;
  clock_mhz: number;
  sram_kb: number;
  dram_bw_gbps: number;
  energy_per_mac_pj: number;
  energy_per_dram_byte_pj: number;
  description: string;
}

export interface LayerCost {
  index: number;
  name: string;
  op_type: string;
  is_depthwise: boolean;
  macs: number;
  dram_bytes: number;
  compute_cycles: number;
  memory_cycles: number;
  layer_cycles: number;
  bound: 'compute' | 'memory';
  latency_us: number;
  mac_utilization: number;
  arithmetic_intensity: number;
  energy_pj: number;
  efficiency: number;
}

export interface CostModelResult {
  profile: NPUProfile;
  total_macs: number;
  total_dram_bytes: number;
  total_latency_us: number;
  total_energy_uj: number;
  effective_tops: number;
  avg_utilization: number;
  compute_bound_layers: number;
  memory_bound_layers: number;
  layers: LayerCost[];
}

// --- quantization (real) ---

export interface QuantResult {
  fp32_bytes: number;
  int8_bytes: number;
  size_reduction_pct: number;
  int8_op_histogram: Record<string, number>;
  quantized_op_count: number;
  output_cosine_similarity: number;
  output_relative_l2_error: number;
  eval_samples: number;
  int8_path: string;
  note: string;
  error: string;
}

// --- latency (real, CPU reference) ---

export interface LatencyMeasurement {
  label: string;
  mean_ms: number;
  median_ms: number;
  p90_ms: number;
  runs: number;
}

export interface OrtLayerTiming {
  name: string;
  op_type: string;
  duration_us: number;
}

// --- full pipeline result ---

export interface PipelineResult {
  model_id: string;
  model_name: string;
  npu_profile_id: string;
  analysis: GraphAnalysis;
  quantization: QuantResult;
  latency: { fp32: LatencyMeasurement; int8: LatencyMeasurement | null };
  ort_layer_profile: OrtLayerTiming[];
  cost_fp32: CostModelResult;
  cost_int8: CostModelResult;
}

// --- Program Cockpit ---

export interface Discipline {
  id: number;
  key: string;
  name: string;
  color: string;
  sort_order: number;
}

export interface Milestone {
  id: number;
  discipline_id: number;
  discipline_key: string;
  discipline_color: string;
  name: string;
  start_date: string;     // YYYY-MM-DD
  end_date: string;
  status: 'not_started' | 'in_progress' | 'at_risk' | 'done' | 'blocked';
  percent_complete: number;
  owner: string | null;
  notes: string | null;
}

export interface Dependency {
  id: number;
  from_milestone_id: number;
  to_milestone_id: number;
  dep_type: string;
  lag_days: number;
}

export interface Risk {
  id: number;
  title: string;
  description: string | null;
  discipline_id: number | null;
  discipline_key: string | null;
  likelihood: number;
  impact: number;
  severity: number;
  status: 'open' | 'mitigating' | 'closed';
  mitigation: string | null;
  owner: string | null;
  source: 'manual' | 'auto_from_pipeline';
  linked_pipeline_run_id: number | null;
  created_at: string;
}

export interface KpiSnapshot {
  id: number;
  snapshot_date: string;
  schedule_variance_pct: number;
  milestones_on_track: number;
  milestones_at_risk: number;
  open_risks: number;
  high_severity_risks: number;
  avg_output_fidelity: number | null;
  avg_npu_utilization: number | null;
  customer_sat_score: number | null;
  verification_coverage_pct: number | null;
}

export interface ProgramSummary {
  program_name: string;
  target_date: string;
  milestone_count: number;
  on_track: number;
  at_risk: number;
  blocked: number;
  done: number;
  open_risks: number;
  high_severity_risks: number;
  latest_kpi: KpiSnapshot | null;
}

// --- background job ---

export interface PipelineJob {
  job_id: string;
  kind: string;
  status: 'queued' | 'running' | 'done' | 'error';
  phase: string;
  progress: number;
  result: PipelineResult | null;
  error: string | null;
  created: number;
  updated: number;
  meta: Record<string, unknown>;
}
