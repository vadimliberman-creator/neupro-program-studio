# NeuPro Program Studio

> A portfolio demo for an **R&D Technical Project Manager, AI Division** role —
> an edge-AI / NPU **Deployment Lab** + R&D **Program Cockpit**, joined by a
> one-click bridge that turns real model-deployment numbers into program risks
> and KPIs.

![Bridge promoted](docs/screenshots/03_bridge_promoted.png)

The app is the kind of tool a TPM in an NPU IP organization would want on a
second monitor: technical depth on the left (real ONNX graph analysis, real INT8
quantization, modeled NPU cost) and the cross-functional program view on the
right (schedule, risk register, KPIs, executive PDF). The two halves are
deliberately connected — that's the demo's point.

---

## Real vs. modeled

This distinction is the project's central honesty principle and is surfaced
everywhere it matters:

| Real (computed from the actual model) | Modeled (transparent analytical cost model) |
|---|---|
| ONNX graph topology, op types, tensor shapes | NPU cycle counts, latency, effective TOPS |
| Per-layer MAC / FLOP counts | NPU utilization %, energy estimates |
| Parameter counts, weight byte sizes | Compute-bound vs. memory-bound classification |
| INT8 quantization (ONNX Runtime), file-size delta | — |
| FP32 vs INT8 output fidelity (cosine sim + L2 error) | — |
| CPU reference latency (ONNX Runtime) | — |
| Per-node ORT profiler timing | — |

Ceva's real SDK numbers and silicon performance aren't public, so the NPU
hardware mapping is a **documented analytical roofline model** — every formula
is in [`COST_MODEL.md`](COST_MODEL.md), every parameter is labeled illustrative.
Modeling them transparently is the honest move; fake-precise "measured" numbers
would be worse.

---

## Architecture

Two halves connected by one bridge.

### 🔧 Deployment Lab (the technical half)

| Page | What it shows |
|---|---|
| **Model Lab** | Model Zoo + NPU profile picker. Runs the full pipeline as a background job with a live stepper. Lands on a FP32 vs INT8 cost comparison with the modeled speedup. |
| **Layer Profiler** | Per-layer execution timeline (colored compute- vs memory-bound), classic roofline scatter (arithmetic intensity vs utilization), and a full per-layer table. FP32/INT8 toggle. |
| **Quantization** | Real INT8 results: file size, output fidelity (cosine sim, relative L2 error), quantized op count, FP32 vs INT8 CPU reference latency, and a graph-level op-histogram comparison. |

**The pipeline** (background job, polled from the UI):

1. **Load** the bundled ONNX model
2. **Parse ONNX** — real op types, tensor shapes, MAC/FLOP counts, parameter
   counts, the dependency DAG ([`pipeline/graph_analyzer.py`](backend/pipeline/graph_analyzer.py))
3. **Quantize** — real static INT8 (QDQ) via
   [`onnxruntime.quantization`](backend/pipeline/quantizer.py)
4. **Measure CPU latency** — real ORT inference timing, FP32 vs INT8
5. **Per-node profile** — real `enable_profiling` JSON, top-N slowest ops
6. **NPU cost model** — documented roofline, FP32 + INT8 side by side
   ([`pipeline/npu_cost_model.py`](backend/pipeline/npu_cost_model.py))

![Model Lab results](docs/screenshots/02_model_lab_results.png)
![Layer Profiler — roofline](docs/screenshots/04_layer_profiler.png)
![Quantization view](docs/screenshots/05_quantization.png)

The cost model gets quantization's effect right by *deriving* the speedup
from the real byte-size reduction (INT8 weights = 1 byte/param, INT8 activations
also drop 4×) rather than awarding it. MobileNetV2 stays memory-bound on the
`NeuPro-M`-class profile (its known real-world characteristic — depthwise
separable convolutions); ResNet-18 with dense 3×3 convs shifts more
compute-bound under INT8.

### 📊 Program Cockpit (the management half)

A realistic seeded program — **"NeuPro-X r2 — Tape-out to Customer RTL Drop"** —
~9 months, 32 milestones across **7 R&D disciplines**: RTL/VLSI, Verification,
Firmware, Graph Compiler, SDK/Toolchain, Customer Enablement, Model Zoo. ~28
cross-discipline dependencies. 10 program risks of varied severity. 6 KPI
snapshots over the past 5 months tell a credible slipping-then-recovering story.

| Page | What it shows |
|---|---|
| **Integrated Schedule** | Swimlane Gantt by discipline, color-coded milestone bars, today marker, per-bar status + progress + owner. |
| **Risk Register** | 5×5 likelihood × impact heatmap, severity buckets, sortable table. Pipeline-promoted auto-risks are marked with a sparkle icon. |
| **Program KPIs** | Headline KPI cards (schedule variance, milestone breakdown, open / high-severity risks, verification coverage, customer sat, pipeline-driven quality), plus two trend charts. |
| **Executive Report** | One-click PDF generation (3+ pages, color-coded, severity-sorted) and the AI Program Risk Analyst as an inline panel. |

![Integrated Schedule](docs/screenshots/06_schedule.png)
![Risk Register](docs/screenshots/07_risk_register.png)
![Program KPIs](docs/screenshots/08_program_kpis.png)

### 🌉 The bridge

The headline demo moment. When a Deployment Lab pipeline run finishes, a
**"Promote to Program Cockpit"** button appears. One click:

1. **Persists** the run as a `PipelineRun` row in the database.
2. **Generates auto-risks** from rules in
   [`cockpit/risk_rules.py`](backend/cockpit/risk_rules.py) — e.g. output
   fidelity below budget → Graph Compiler risk, low NPU utilization → scheduler
   risk, latency above frame budget → firmware/SDK risk. Each carries
   `source=auto_from_pipeline` and a backlink to the run.
3. **Refreshes** today's `KpiSnapshot` so the Cockpit's *quality KPIs* are
   literally driven by real model-analysis numbers.

The auto-risks then show up in the Risk Register with a sparkle marker, and the
KPI dashboard's "Quality from pipeline" card flips from `—` to the live cosine
similarity. Technical and program halves are now talking.

### 🤖 AI Program Risk Analyst (optional)

If `ANTHROPIC_API_KEY` is set, Claude Sonnet 4.6 wears three hats — *Schedule
Analyst*, *Technical Quality Analyst*, *Customer Risk Analyst* — over the live
cockpit state and produces a synthesized markdown program risk assessment with
a prioritized action list for the next two weeks. The narrative can be embedded
into the executive PDF or viewed inline.

![Executive Report with AI Analyst output](docs/screenshots/10_executive_report_ai.png)

A second analyst, the **Model Deployment Advisor**, reasons over real pipeline
results (graph stats + quant metrics + cost model output) and returns deployment
guidance — bottleneck layers and why, compiler/scheduler recommendations,
customer messaging.

---

## Quick start

### Prerequisites

- Python 3.11 or 3.12 (64-bit)
- Node 20+ and npm
- About 1 GB of disk space for the bundled models + dependencies

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate         # Windows
# source .venv/bin/activate    # macOS / Linux
pip install -r requirements.txt
uvicorn main:app --port 8000
```

The first run will download torchvision weights and export ResNet-18 to ONNX
(MobileNetV2 ships pre-exported in `backend/models_zoo/`).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints (default `http://localhost:5173`). The dev server
proxies `/api` to the backend on port 8000.

### Optional — AI analysts

Copy `.env.example` to `.env` at the project root and fill in your Anthropic
key. The app works fully without it; the AI analyst panels just stay disabled
with a clear notice.

```ini
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Tech stack

| Layer | Choice |
|---|---|
| Backend | FastAPI · SQLAlchemy · SQLite · Uvicorn |
| Real ML pipeline | `onnx` · `onnxruntime` · `torch` (CPU) · `torchvision` |
| PDF generation | `reportlab` (pure Python — no system deps required) |
| AI | `anthropic` SDK · Claude Sonnet 4.6 |
| Frontend | React 19 · TypeScript 5.9 · Vite 7 |
| Charts | `recharts` 3 |
| Markdown rendering | `react-markdown` + `remark-gfm` + `rehype-sanitize` |
| Icons | `lucide-react` |

---

## Why this project exists

This is a portfolio piece for an **R&D Technical Project Manager, AI Division**
role at [Ceva](https://www.ceva-ip.com), a semiconductor IP company whose
NeuPro NPU family, CDNN graph compiler, and NeuPro Studio SDK are exactly the
parts of a real edge-AI stack this app sketches.

The TPM role coordinates programs spanning RTL/VLSI, verification, firmware,
graph compiler, SDK, Model Zoo, and customer enablement — from PRD to
production silicon. A working demo that touches every one of those disciplines,
shows the *technical* signal flowing into the *program* signal, and is honest
about what's real vs modeled, is the kind of artifact this role is supposed
to be able to talk fluently about.

---

## Limitations, stated plainly

- Calibration / fidelity inputs are synthetic standard-normal tensors, not real
  images — labeled honestly throughout. With licensed image data the cosine
  similarity would be tighter (~0.99 vs the ~0.92 shown).
- The NPU cost model does not simulate full layer-fusion, tiling-strategy, or
  pipeline-overlap decisions. Each layer is costed independently with a single
  fusion-boundary fraction.
- "Dynamic" INT8 quantization is intentionally not offered: on Conv-heavy CNNs
  it emits `ConvInteger` ops the ORT CPU provider can't execute, which would
  leave the demo with a non-runnable INT8 model. Static INT8 (QDQ) does run on
  CPU and produces the real numbers you see.
- CPU INT8 latency is **not** systematically faster than CPU FP32 — this is a
  real ORT-on-x64 characteristic, not a bug. The demo points it out as a
  teaching moment: the speedup belongs to dedicated INT8 hardware, which is
  exactly what the modeled NPU side shows.
- The schedule's "today" is fixed at 2026-05-15 to match the seeded program
  window.

---

## Layout

```
NeuProProgramStudio/
├─ README.md
├─ COST_MODEL.md             # full NPU cost-model formulas
├─ CLAUDE.md                 # safety rules for AI coding agents
├─ docker-compose.yml
├─ .env.example
├─ backend/
│  ├─ main.py                # FastAPI app + middleware + router includes
│  ├─ config.py              # pydantic-settings, never hardcodes secrets
│  ├─ database.py            # SQLAlchemy engine + session
│  ├─ seed_loader.py         # idempotent NPU-program seeder
│  ├─ pipeline/              # real ONNX/ORT/torch pipeline + modeled NPU cost
│  ├─ cockpit/               # program domain models + bridge rules + API
│  ├─ ai/                    # Claude analysts (risk + deployment)
│  ├─ reports/               # ReportLab status-PDF generator
│  ├─ models_zoo/            # bundled ONNX models + manifest
│  └─ seed/program_seed.json # the realistic NPU program
└─ frontend/
   └─ src/
      ├─ App.tsx             # tab routing shell
      ├─ store.tsx           # shared StudioContext (pipeline result + selections)
      ├─ utils/api.ts        # fetch with timeout + error parsing
      ├─ components/         # Sidebar, MetricCard, Stepper, Placeholder
      ├─ pages/              # 7 page components
      └─ types/index.ts      # types mirroring backend schemas
```
