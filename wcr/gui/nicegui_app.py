"""Quarterly Report Explainer: NiceGUI front end.

Run: uv run python -m wcr.gui.nicegui_app        (port from config/gui.toml, default 8080)
"""
from __future__ import annotations

import logging

from nicegui import run, ui

from wcr.gui import theme
from wcr.gui.compose import index_status
from wcr.gui.core import Core, make_core
from wcr.gui.ollama import ServiceUnavailable
from wcr.gui.pdf import render_pdf
from wcr.gui.runs import RunSnapshot
from wcr.gui.session import InvalidRequest, RunBusy, RunRequest

log = logging.getLogger("wcr.gui.nicegui")

_core: Core | None = None


def core() -> Core:
    global _core
    if _core is None:
        _core = make_core("nicegui")
    return _core


CSS = f"""
<style>
  body {{ background: {theme.SURFACE}; font-family: {theme.FONT}; color: {theme.NAVY}; }}
  .qre-logo {{ background: {theme.TEAL}; width: 40px; height: 40px; border-radius: 10px; display: flex;
      align-items: center; justify-content: center; font-size: 20px; }}
  .qre-card {{ background: white; border: 1px solid {theme.BORDER}; border-radius: {theme.RADIUS};
      box-shadow: 0 1px 2px rgba(15,42,74,.06); }}
  .qre-metric {{ background: white; border: 1px solid {theme.BORDER}; border-radius: 10px; padding: 6px 4px;
      text-align: center; flex: 1; }}
  .qre-metric .v {{ font-weight: 700; font-size: 1.05rem; color: {theme.NAVY}; }}
  .qre-metric .l {{ font-size: .68rem; color: {theme.TEXT_MUTED}; text-transform: uppercase; }}
  .qre-section {{ color: {theme.TEXT_MUTED}; font-size: .78rem; text-transform: uppercase; letter-spacing: .04em; }}
  .qre-old {{ background: #FEF2F2; border-left: 3px solid {theme.RED}; padding: 6px 10px; border-radius: 6px; }}
  .qre-new {{ background: #F0FDF4; border-left: 3px solid {theme.GREEN}; padding: 6px 10px; border-radius: 6px; }}
  .qre-h {{ font-weight: 700; font-size: .95rem; color: {theme.NAVY}; margin-top: 4px; }}
  .qre-muted {{ color: {theme.TEXT_MUTED}; font-size: .85rem; }}
</style>
"""


def metric(parent, label: str, value: str):
    with parent:
        with ui.element("div").classes("qre-metric"):
            v = ui.label(value).classes("v")
            ui.label(label).classes("l")
    return v


def render_findings(container, results, filter_value: str = "All") -> None:
    with container:
        if not results:
            with ui.card().classes("qre-card w-full"):
                ui.label("No changes were found between the two filings.").classes("qre-muted")
            return
        for i, (c, a) in enumerate(results, 1):
            if filter_value == "Explained" and a.abstain or filter_value == "Abstained" and not a.abstain:
                continue
            label, color = theme.chip_for(a)
            with ui.card().classes("qre-card w-full gap-1"):
                ui.label(f"#{i} · {theme.section_label(c.section)} · similarity {c.similarity:.2f}").classes("qre-section")
                with ui.row().classes("gap-1"):
                    ui.badge(label, color=color).classes("px-2 py-1")
                    if c.numbers_changed:
                        ui.badge("Numbers changed", color=theme.AMBER).classes("px-2 py-1")
                    if c.signal_changed:
                        ui.badge("Signal words changed", color=theme.NAVY_LIGHT).classes("px-2 py-1")
                ui.label(("Reason: " if a.abstain else "Why: ") + a.rationale)
                if a.evidence:
                    ui.label("Evidence: " + " · ".join(f"“{e}”" for e in a.evidence)).classes("italic text-sm")
                ui.label("OLD  " + (c.old or "— new sentence")).classes("qre-old w-full text-sm")
                ui.label("NEW  " + (c.new or "— removed sentence")).classes("qre-new w-full text-sm")


def summary(container, results, status: str) -> None:
    abstained = sum(a.abstain for _, a in results)
    negative = sum(a.direction == "more_negative" and not a.abstain for _, a in results)
    risk = sum(a.change_type == "risk_added" and not a.abstain for _, a in results)
    with container:
        row = ui.row().classes("w-full gap-2 no-wrap")
    for label, value in [("Status", status.title()), ("Findings", str(len(results))), ("Risks added", str(risk)),
                         ("More negative", str(negative)), ("Abstained", str(abstained))]:
        metric(row, label, value)


@ui.page("/")
def index() -> None:
    c = core()
    S = c.settings
    session = c.session
    ui.page_title(S.title)
    ui.colors(primary=theme.TEAL, secondary=theme.NAVY, accent=theme.TEAL, positive=theme.GREEN,
              negative=theme.RED, warning=theme.AMBER, info=theme.BLUE)
    ui.add_head_html(CSS)
    state = {"sig": None, "was_active": False, "feed_version": 0, "filter": "All", "history_filter": "All",
             "opened": None}

    # ---------- header ----------
    with ui.header().classes("items-center px-6 py-3 gap-4").style(
            f"background: linear-gradient(90deg, {theme.NAVY} 0%, {theme.NAVY_LIGHT} 100%)"):
        ui.html('<div class="qre-logo">📊</div>', sanitize=False)
        with ui.column().classes("gap-0"):
            ui.label(S.title).classes("text-xl font-bold text-white")
            ui.label(S.subtitle).classes("text-sm").style("color:#CBD5E1")

    # ---------- stop dialog ----------
    with ui.dialog() as stop_dlg, ui.card().classes("qre-card p-6 gap-3"):
        ui.label("Stop model").classes("text-lg font-bold")
        stop_text = ui.label()
        stop_hint = ui.label("The changes explained so far are saved as a cancelled run.").classes("qre-muted")
        with ui.row().classes("w-full justify-end"):
            keep_btn = ui.button("Keep running", on_click=lambda: (stop_dlg.close(),
                                                                    log.info("stop dismissed", extra={"frontend": "nicegui"}))
                                 ).props("flat color=secondary")
            ui.button("Confirm", on_click=lambda: confirm_stop()).props("unelevated color=negative")

    # ---------- left panel ----------
    with ui.left_drawer(value=True, bordered=True).props("width=350").classes("p-4 gap-2").style(
            f"background:{theme.SURFACE}"):
        ui.label("Analysis").classes("qre-h")
        ticker = ui.input("Equity ticker", placeholder="e.g. AAPL").props("outlined dense clearable maxlength=12") \
            .classes("w-full")
        ticker_err = ui.label().classes("text-sm").style(f"color:{theme.RED}")
        ticker_err.set_visibility(False)
        mode = ui.select(theme.MODES, value=S.default_mode, label="Comparison mode").props("outlined dense") \
            .classes("w-full")
        llm = ui.select([], label="Reasoning model").props("outlined dense").classes("w-full")
        llm_err = ui.label().classes("text-sm").style(f"color:{theme.RED}")
        llm_err.set_visibility(False)
        retry_btn = ui.button("Retry", icon="refresh", on_click=lambda: load_models()).props("flat dense")
        retry_btn.set_visibility(False)
        embed = ui.select(list(S.embed_options), value=S.default_embed, label="Embedding model",
                          on_change=lambda: check_index()).props("outlined dense").classes("w-full")
        index_note = ui.label("First run with this model will be slower: it builds a new index.") \
            .classes("text-sm p-2 rounded").style(f"background:{theme.TEAL_LIGHT}")
        index_note.set_visibility(False)
        run_btn = ui.button("Run analysis", icon="play_arrow", on_click=lambda: start_run()) \
            .props("unelevated").classes("w-full")

        ui.separator().classes("my-2")
        ui.label("Token use (this run)").classes("qre-h")
        tok_row = ui.row().classes("w-full gap-2 no-wrap")
        tok_in = metric(tok_row, "Input", "0")
        tok_out = metric(tok_row, "Output", "0")
        tok_total = metric(tok_row, "Total", "0")

        ui.label("Model").classes("qre-h")
        model_status = ui.column().classes("gap-1 w-full")
        with ui.row().classes("w-full gap-2 no-wrap"):
            ui.button("Stop model", icon="stop_circle", on_click=lambda: open_stop()) \
                .props("outline color=negative dense").classes("flex-1")
            unload_btn = ui.button("Unload from GPU", icon="memory", on_click=lambda: unload_gpu()) \
                .props("outline color=secondary dense").classes("flex-1")

        ui.separator().classes("my-2")
        ui.label("Hardware").classes("qre-h")
        hardware = ui.column().classes("gap-1 w-full")
        ui.space()
        ui.label(theme.DISCLAIMER).classes("qre-muted text-xs")

    # ---------- main ----------
    with ui.tabs().classes("w-full").props("align=left active-color=primary indicator-color=primary") as tabs:
        tab_run = ui.tab("Analysis", icon="insights")
        tab_hist = ui.tab("History", icon="history")
        tab_act = ui.tab("Activity log", icon="terminal")
    with ui.tab_panels(tabs, value=tab_run, on_change=lambda e: on_tab(e.value)) \
            .classes("w-full bg-transparent").props("animated=false"):
        with ui.tab_panel(tab_run).classes("p-0"):
            run_area = ui.column().classes("w-full gap-3")
        with ui.tab_panel(tab_hist).classes("p-0 gap-3"):
            hist_empty = ui.label("No saved runs yet.").classes("qre-muted")
            hist_table = ui.table(rows=[], columns=[
                {"name": "time", "label": "Time (UTC)", "field": "time", "sortable": True, "align": "left"},
                {"name": "ticker", "label": "Ticker", "field": "ticker", "sortable": True, "align": "left"},
                {"name": "mode", "label": "Mode", "field": "mode", "align": "left"},
                {"name": "llm", "label": "Reasoning model", "field": "llm", "align": "left"},
                {"name": "embed", "label": "Embedding model", "field": "embed", "align": "left"},
                {"name": "status", "label": "Status", "field": "status", "align": "left"},
                {"name": "findings", "label": "Findings", "field": "findings"},
                {"name": "tokens", "label": "Tokens", "field": "tokens"},
            ], row_key="run_id", selection="single", pagination=10,
                on_select=lambda e: open_run(e.selection[0]["run_id"] if e.selection else None)) \
                .classes("w-full qre-card").props("flat")
            ui.label("Select a row to open the run.").classes("qre-muted")
            hist_detail = ui.column().classes("w-full gap-3")
        with ui.tab_panel(tab_act).classes("p-0 gap-2"):
            ui.label(f"Also written to {S.log_dir}/gui-nicegui.log (JSON lines) and stderr.").classes("qre-muted")
            activity = ui.log(max_lines=S.activity_lines).classes("w-full qre-card").style(
                "height: 560px; font-size: .8rem")

    ui.label(f"{theme.TITLE} · {theme.DISCLAIMER}").classes("qre-muted text-xs w-full text-center mt-6")

    # ---------- actions ----------

    async def load_models() -> None:
        try:
            names = await run.io_bound(c.ollama.list_models)
        except ServiceUnavailable as e:
            llm.set_options([])
            llm_err.text = str(e)
            llm_err.set_visibility(True)
            retry_btn.set_visibility(True)
            update_buttons()
            return
        retry_btn.set_visibility(False)
        if not names:
            llm_err.text = "No reasoning model installed. Run `ollama pull qwen2.5:3b`."
            llm_err.set_visibility(True)
        else:
            llm_err.set_visibility(False)
        llm.set_options(names, value=c.pick_llm(names))
        update_buttons()

    async def check_index() -> None:
        needed = await run.io_bound(index_status, S, embed.value)
        index_note.set_visibility(bool(needed))

    def start_run() -> None:
        try:
            session.start(RunRequest(ticker.value, mode.value, llm.value, embed.value))
        except InvalidRequest as e:
            ticker_err.text = str(e)
            ticker_err.set_visibility(True)
            return
        except RunBusy as e:
            ui.notify(str(e), type="warning")
            return
        ticker_err.set_visibility(False)
        ticker.value = (ticker.value or "").strip().upper()
        tabs.set_value(tab_run)
        log.info("run clicked", extra={"frontend": "nicegui", "ticker": ticker.value, "mode": mode.value})
        refresh_live()

    def open_stop() -> None:
        active = session.view().active
        stop_text.text = ("Cancel the running analysis and stop the model?" if active
                          else f"Stop {llm.value or S.default_llm} and free its memory?")
        stop_hint.set_visibility(active)
        keep_btn.text = "Keep running" if active else "Cancel"
        stop_dlg.open()

    async def confirm_stop() -> None:
        stop_dlg.close()
        try:
            msg = await run.io_bound(session.stop_model, llm.value or S.default_llm)
            ui.notify(msg, type="positive")
        except ServiceUnavailable as e:
            ui.notify(str(e), type="negative")
        log.info("stop confirmed", extra={"frontend": "nicegui", "model": llm.value})
        await refresh_hardware()

    async def unload_gpu() -> None:
        try:
            msg = await run.io_bound(session.unload_gpu)
            ui.notify(msg, type="positive")
        except (RunBusy, ServiceUnavailable) as e:
            ui.notify(str(e), type="warning")
        await refresh_hardware()

    def update_buttons(has_loaded: bool | None = None) -> None:
        active = session.view().active
        run_btn.set_enabled(not active and bool(llm.value))
        if has_loaded is not None:
            unload_btn.set_enabled(not active and has_loaded)

    def on_tab(value) -> None:
        if value in (tab_hist, "History"):
            refresh_history()

    # ---------- live views ----------

    def refresh_live() -> None:
        v = session.view()
        tok_in.text, tok_out.text, tok_total.text = (f"{v.tokens.input_tokens:,}", f"{v.tokens.output_tokens:,}",
                                                     f"{v.tokens.total:,}")
        sig = (v.status, v.done, v.total, v.run_id, v.tokens.total, state["filter"])
        if sig == state["sig"]:
            return
        state["sig"] = sig
        if state["was_active"] and not v.active:
            refresh_history()
            update_buttons()
        if v.active != state["was_active"]:
            update_buttons()
        state["was_active"] = v.active

        run_area.clear()
        with run_area:
            if v.status == "idle":
                with ui.card().classes("qre-card w-full p-6 gap-2"):
                    ui.label("Explain what changed in a 10-Q").classes("text-lg font-bold")
                    ui.label("Enter a ticker on the left, pick Sequential (vs the previous quarter) or YoY "
                             "(vs the same quarter last year), choose the models, and press Run analysis.") \
                        .classes("qre-muted")
                    ui.label("Code finds the sentences that changed; the local reasoning model labels each one and "
                             "quotes its evidence, or abstains when it cannot.").classes("qre-muted")
                return
            req = v.request
            ui.label(f"{req.ticker} · {theme.MODES[req.mode]}").classes("text-lg font-bold")
            ui.label(f"Reasoning model {req.llm_model} · embedding model {req.embed_model}"
                     + (f" · run {v.run_id}" if v.run_id else "")).classes("qre-muted")
            if v.active:
                with ui.card().classes("qre-card w-full gap-2"):
                    with ui.row().classes("items-center gap-3"):
                        ui.spinner(size="md", color="primary")
                        ui.label(v.stage_text + (f"  {v.done}/{v.total}" if v.total else ""))
                    ui.linear_progress(value=v.progress or 0, show_value=False, size="10px") \
                        .props("rounded" + ("" if v.progress is not None else " indeterminate"))
                    ui.label(f"Tokens so far: {v.tokens.total:,}").classes("qre-muted")
            elif v.status == "failed":
                with ui.card().classes("qre-card w-full").style(f"border-left: 4px solid {theme.RED}"):
                    ui.label(v.error or "The run failed.").style(f"color:{theme.RED}")
            else:
                summary(run_area, v.results, v.status)
                if v.status == "cancelled":
                    ui.label("Run cancelled. The changes explained before the stop are shown and saved.") \
                        .classes("p-2 rounded w-full").style("background:#FEF3C7")
                if v.run_id:
                    pdf_button(v.run_id, req.ticker)
            if v.results:
                ui.toggle(["All", "Explained", "Abstained"], value=state["filter"],
                          on_change=lambda e: (state.update(filter=e.value), refresh_live()))
                findings = ui.column().classes("w-full gap-2")
                render_findings(findings, v.results, state["filter"])

    def pdf_button(run_id: str, ticker_text: str) -> None:
        async def save() -> None:
            snap = await run.io_bound(c.store.get, run_id)
            if not snap:
                ui.notify("This run has not been saved yet.", type="warning")
                return
            data = await run.io_bound(render_pdf, snap)
            ui.download(data, f"quarterly-report-{ticker_text}-{run_id}.pdf", "application/pdf")
            log.info("pdf saved", extra={"run_id": run_id, "frontend": "nicegui"})
        ui.button("Save as PDF", icon="picture_as_pdf", on_click=save).props("unelevated")

    def refresh_history() -> None:
        items = c.store.list()
        hist_empty.set_visibility(not items)
        hist_table.set_visibility(bool(items))
        hist_table.rows = [{
            "run_id": i.run_id, "time": i.started_at.replace("T", " ")[:19], "ticker": i.ticker,
            "mode": theme.MODES.get(i.mode, "not recorded") if i.mode else "not recorded",
            "llm": i.llm_model, "embed": i.embed_model or "not recorded", "status": i.status,
            "findings": i.findings_count, "tokens": theme.fmt_tokens(i.total_tokens)} for i in items]
        hist_table.update()

    def open_run(run_id: str | None, filter_value: str = "All") -> None:
        hist_detail.clear()
        if not run_id:
            return
        snap: RunSnapshot | None = c.store.get(run_id)
        if not snap:
            return
        if state["opened"] != run_id:
            state["opened"] = run_id
            log.info("history opened", extra={"run_id": run_id, "frontend": "nicegui"})
        with hist_detail:
            ui.separator()
            mode_text = theme.MODES.get(snap.mode, "mode not recorded") if snap.mode else "mode not recorded"
            ui.label(f"{snap.ticker} · {mode_text}").classes("text-lg font-bold")
            ui.label(f"Run {snap.run_id} · {snap.started_at} · reasoning {snap.llm_model} · embedding "
                     f"{snap.embed_model or 'not recorded'} · tokens {theme.fmt_tokens(snap.input_tokens)} in / "
                     f"{theme.fmt_tokens(snap.output_tokens)} out").classes("qre-muted")
            summary(hist_detail, snap.findings, snap.status)
            pdf_button(snap.run_id, snap.ticker)
            ui.toggle(["All", "Explained", "Abstained"], value=filter_value,
                      on_change=lambda e: open_run(run_id, e.value))
            findings = ui.column().classes("w-full gap-2")
            render_findings(findings, snap.findings, filter_value)

    async def refresh_hardware() -> None:
        try:
            loaded = await run.io_bound(c.ollama.loaded)
            ok = True
        except ServiceUnavailable:
            loaded, ok = [], False
        model_status.clear()
        with model_status:
            if not ok:
                with ui.row().classes("items-center gap-2"):
                    ui.badge("Unavailable", color=theme.RED)
                    ui.label("Ollama not reachable").classes("qre-muted")
            elif not loaded:
                with ui.row().classes("items-center gap-2"):
                    ui.badge("Stopped", color=theme.GREY)
                    ui.label("no model in memory").classes("qre-muted")
            for m in loaded:
                where = f"{theme.fmt_mib(m.size_vram // 2**20)} on GPU" if m.on_gpu else "CPU only"
                with ui.row().classes("items-center gap-2"):
                    ui.badge("Loaded", color=theme.GREEN)
                    ui.label(m.name).classes("font-bold")
                    ui.label(where).classes("qre-muted")
        update_buttons(has_loaded=bool(loaded))

        info = await run.io_bound(c.gpu.read)
        hardware.clear()
        with hardware:
            if not info.available:
                ui.label("No NVIDIA GPU detected").classes("qre-muted")
            for g in info.gpus:
                ui.label(g.name).classes("font-bold text-sm")
                ui.linear_progress(value=g.used_fraction, show_value=False, size="10px").props("rounded")
                ui.label(f"{theme.fmt_mib(g.memory_used_mib)} / {theme.fmt_mib(g.memory_total_mib)} used") \
                    .classes("qre-muted")

    def refresh_activity() -> None:
        new = c.feed.version - state["feed_version"]
        if new <= 0:
            return
        lines = c.feed.lines()
        for line in lines[-min(new, len(lines)):]:
            activity.push(line)
        state["feed_version"] = c.feed.version

    # ---------- timers ----------
    ui.timer(0.1, load_models, once=True)
    ui.timer(0.2, check_index, once=True)
    ui.timer(1.0, refresh_live)
    ui.timer(1.0, refresh_activity)
    ui.timer(5.0, refresh_hardware)
    refresh_history()
    log.info("page opened", extra={"frontend": "nicegui"})


def main() -> None:
    settings = core().settings
    ui.run(host="0.0.0.0", port=settings.nicegui_port, title=settings.title, favicon="📊", reload=False,
           show=False, uvicorn_logging_level="warning")


if __name__ in {"__main__", "__mp_main__"}:
    main()
