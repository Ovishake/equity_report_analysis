"""Save one run as a PDF (fpdf2, built-in fonts, no system libraries)."""
from __future__ import annotations

import logging

from fpdf import FPDF

from wcr.gui import theme
from wcr.gui.runs import RunSnapshot

log = logging.getLogger(__name__)

# The built-in PDF fonts are Latin-1 only: map common typography, replace the rest with "?".
_ASCII = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"',
    "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-",
    "…": "...", " ": " ", "•": "*", "·": "*", " ": " ", "​": "",
})


def safe(text: str | None) -> str:
    return (text or "").translate(_ASCII).encode("latin-1", "replace").decode("latin-1")


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class _Doc(FPDF):
    def header(self):
        self.set_fill_color(*_rgb(theme.NAVY))
        self.rect(0, 0, self.w, 18, "F")
        self.set_xy(self.l_margin, 5)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, theme.TITLE)
        self.set_text_color(0, 0, 0)
        self.set_y(24)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*_rgb(theme.TEXT_MUTED))
        self.cell(0, 6, safe(f"{theme.DISCLAIMER}   Page {self.page_no()}/{{nb}}"), align="C")


def render_pdf(run: RunSnapshot, compress: bool = True) -> bytes:
    pdf = _Doc(format="A4")
    pdf.set_compression(compress)
    pdf.set_auto_page_break(True, margin=16)
    pdf.alias_nb_pages()
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    def text(s: str, size=10, style="", color=theme.NAVY, h=5.0):
        pdf.set_font("Helvetica", style, size)
        pdf.set_text_color(*_rgb(color))
        pdf.multi_cell(width, h, safe(s), new_x="LMARGIN", new_y="NEXT")

    text(f"{run.ticker}: what changed", 16, "B")
    pdf.ln(1)
    mode = theme.MODES.get(run.mode, "not recorded") if run.mode else "not recorded"
    details = [
        ("Run", run.run_id), ("Status", run.status), ("Comparison", mode),
        ("Reasoning model", run.llm_model), ("Embedding model", run.embed_model or "not recorded"),
        ("Prompt version", run.prompt_version), ("Started (UTC)", run.started_at), ("Ended (UTC)", run.ended_at),
        ("Filings (new / old)", f"{run.new_accession or '-'} / {run.old_accession or '-'}"),
        ("Tokens (in / out / total)", f"{theme.fmt_tokens(run.input_tokens)} / "
                                      f"{theme.fmt_tokens(run.output_tokens)} / {theme.fmt_tokens(run.total_tokens)}"),
        ("Findings", f"{len(run.findings)} ({run.abstained} abstained)"),
    ]
    pdf.set_fill_color(*_rgb(theme.SURFACE))
    for label, value in details:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*_rgb(theme.TEXT_MUTED))
        pdf.cell(48, 6, safe(label), fill=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*_rgb(theme.NAVY))
        pdf.cell(width - 48, 6, safe(str(value)), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    if not run.findings:
        text("No findings were recorded for this run.", 10, "I", theme.TEXT_MUTED)

    for i, (c, a) in enumerate(run.findings, 1):
        label, color = theme.chip_for(a)
        pdf.set_draw_color(*_rgb(theme.BORDER))
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2)
        text(f"{i}. {label}   [{theme.section_label(c.section)}]", 11, "B", color)
        text(("Reason: " if a.abstain else "Why: ") + a.rationale, 10)
        if a.evidence:
            text("Evidence: " + " | ".join(f'"{e}"' for e in a.evidence), 9, "I")
        text("OLD: " + (c.old or "- (new sentence)"), 9, "", theme.RED)
        text("NEW: " + (c.new or "- (removed sentence)"), 9, "", theme.GREEN)
        pdf.ln(2)

    data = bytes(pdf.output())
    log.info("pdf rendered", extra={"run_id": run.run_id, "count": len(run.findings), "bytes": len(data)})
    return data
