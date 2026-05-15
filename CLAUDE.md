# NeuPro Program Studio - AI Agent Guidelines

This is a portfolio/demo application built to showcase edge-AI / NPU domain expertise
and R&D program-management capability (for a Ceva R&D Technical Project Manager role).

## Strict Rules of Engagement
1. **Never Hardcode Secrets:** Always read API keys from environment variables
   (`os.environ.get()` / `pydantic-settings`). Never write keys, passwords, or tokens
   into source files.
2. **No Destructive Commands:** Never write code or shell scripts that perform recursive
   deletions (`rm -rf`), drop SQL tables (`DROP TABLE`), or wipe database files.
3. **Safe Execution:** Never use `eval()` or `exec()` in Python files.
4. **Honesty about real vs. modeled:** The ONNX graph analysis and quantization are real.
   The NPU hardware numbers (cycles, TOPS, power) come from a transparent analytical cost
   model documented in `COST_MODEL.md` — they are clearly labeled illustrative everywhere
   they appear. Do not present modeled numbers as measured silicon results.
5. **Offline-first:** The demo must run without network access. Models are bundled in
   `backend/models_zoo/`. Only the optional AI-analyst features require connectivity.
