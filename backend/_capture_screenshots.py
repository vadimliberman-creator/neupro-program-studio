"""One-off screenshot capture for the README — run with the dev server live.

Usage:
    ./.venv/Scripts/python.exe _capture_screenshots.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

URL = "http://localhost:5173/"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
VIEWPORT = {"width": 1440, "height": 900}


async def shot(page, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.png"
    await page.screenshot(path=str(path), full_page=False)
    print(f"  {name:24s} -> {path.relative_to(OUT.parent.parent)}")


async def capture():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport=VIEWPORT, device_scale_factor=2)
        page = await ctx.new_page()

        await page.goto(URL, wait_until="networkidle")
        await page.wait_for_selector(".sidebar-item", timeout=10_000)

        # 0 — Deployment Lab default view (pre-run)
        await shot(page, "01_model_lab_picker")

        # 1 — Run pipeline + capture stepper
        await page.click(".run-btn")
        await page.wait_for_selector(".stepper-step", timeout=10_000)
        # wait for completion
        for _ in range(40):
            await page.wait_for_timeout(800)
            done = await page.evaluate(
                "() => [...document.querySelectorAll('.stepper-step')]"
                ".every(s => s.classList.contains('stepper-done'))"
            )
            if done:
                break
        await page.wait_for_selector(".cost-speedup", timeout=20_000)
        await page.wait_for_timeout(800)
        await shot(page, "02_model_lab_results")

        # 2 — Promote
        await page.click(".promote-btn")
        await page.wait_for_selector(".auto-risk-item", timeout=15_000)
        await page.wait_for_timeout(500)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(300)
        await shot(page, "03_bridge_promoted")

        # 3 — Layer Profiler (roofline)
        await page.evaluate("document.getElementById('nav-layerprofiler').click()")
        await page.wait_for_selector(".recharts-bar", timeout=10_000)
        await page.wait_for_timeout(1200)
        await page.evaluate("window.scrollTo(0,0)")
        await shot(page, "04_layer_profiler")

        # 4 — Quantization
        await page.evaluate("document.getElementById('nav-quantization').click()")
        await page.wait_for_selector(".latency-grid", timeout=10_000)
        await page.wait_for_timeout(1000)
        await page.evaluate("window.scrollTo(0,0)")
        await shot(page, "05_quantization")

        # 5 — Integrated Schedule
        await page.evaluate("document.getElementById('nav-schedule').click()")
        await page.wait_for_selector(".schedule-lane", timeout=10_000)
        await page.wait_for_timeout(800)
        await shot(page, "06_schedule")

        # 6 — Risk Register
        await page.evaluate("document.getElementById('nav-risks').click()")
        await page.wait_for_selector(".heatmap", timeout=10_000)
        await page.wait_for_timeout(800)
        await shot(page, "07_risk_register")

        # 7 — Program KPIs
        await page.evaluate("document.getElementById('nav-kpis').click()")
        await page.wait_for_selector(".recharts-line", timeout=10_000)
        await page.wait_for_timeout(1500)
        await page.evaluate("window.scrollTo(0,0)")
        await shot(page, "08_program_kpis")

        # 8 — Executive Report (with AI output if available)
        await page.evaluate("document.getElementById('nav-report').click()")
        await page.wait_for_selector(".report-card", timeout=10_000)
        await page.wait_for_timeout(500)
        await shot(page, "09_executive_report_idle")

        # Try the AI analyst (if key is configured)
        ai_btn = await page.query_selector(".btn-ai")
        if ai_btn and not await ai_btn.is_disabled():
            await ai_btn.click()
            # wait up to 60s for markdown
            try:
                await page.wait_for_selector(".markdown-body h1, .markdown-body h2",
                                              timeout=60_000)
                await page.wait_for_timeout(800)
                await page.evaluate("window.scrollTo(0, 0)")
                await shot(page, "10_executive_report_ai")
            except Exception as exc:
                print(f"  AI analyst not captured: {exc}")

        await browser.close()
    print("done.")


if __name__ == "__main__":
    asyncio.run(capture())
