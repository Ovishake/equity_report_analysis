import logging
import os
from datetime import timedelta
from typing import Literal

from edgar import Company, set_identity

from wcr.models import Filing10Q, FilingRef

log = logging.getLogger(__name__)

Mode = Literal["sequential", "yoy"]


class SecFilings:
    """Download the newest 10-Q of a company and the older 10-Q to compare it with.

    Usage:
        sec = SecFilings()                    # reads EDGAR_IDENTITY from .env
        new, old = sec.latest_pair("AAPL")    # yoy = same quarter last year
    """

    # Section name -> (part, item) in a 10-Q
    SECTIONS = {
        "mdna": ("Part I", "Item 2"),
        "market_risk": ("Part I", "Item 3"),
        "legal": ("Part II", "Item 1"),
        "risk_factors": ("Part II", "Item 1A"),
    }

    def __init__(self, identity: str | None = None, lookback: int = 8):
        # The SEC requires a name and an email with every request.
        identity = identity or os.environ.get("EDGAR_IDENTITY")
        if not identity:
            raise ValueError("EDGAR_IDENTITY is not set. Add it to .env or pass identity=")
        set_identity(identity)
        self.lookback = lookback   # how many recent 10-Qs to look at

    def latest_pair(self, ticker: str, mode: Mode = "yoy") -> tuple[Filing10Q, Filing10Q]:
        """Return (new, old) 10-Q filings with their sections."""
        # 1. List the recent 10-Q filings (metadata only, no documents yet).
        filings = Company(ticker).get_filings(form="10-Q", amendments=False).head(self.lookback)
        filings_by_id = {f.accession_no: f for f in filings}

        # 2. Turn them into simple references.
        refs = []
        for f in filings:
            refs.append(FilingRef(ticker=ticker, accession_no=f.accession_no, period_end=f.report_date))

        # 3. Choose which two filings to compare.
        new_ref, old_ref = self.pick_pair(refs, mode)
        log.info("pair selected", extra={"ticker": ticker, "mode": mode,
                                         "new": new_ref.accession_no, "old": old_ref.accession_no})

        # 4. Download both documents and cut out the sections.
        new = self.load(new_ref, filings_by_id[new_ref.accession_no])
        old = self.load(old_ref, filings_by_id[old_ref.accession_no])
        return new, old

    def load(self, ref: FilingRef, filing) -> Filing10Q:
        """Download one 10-Q document and get its sections."""
        tenq = filing.obj()   # slow: downloads and parses the document
        sections = self.extract_sections(tenq)

        missing = [name for name, text in sections.items() if text is None]
        log.info("sections loaded", extra={"accession_no": ref.accession_no, "missing": missing})
        return Filing10Q(ref=ref, sections=sections)

    @staticmethod
    def pick_pair(refs: list[FilingRef], mode: Mode) -> tuple[FilingRef, FilingRef]:
        """Choose (new, old). sequential = previous 10-Q, yoy = same quarter last year."""
        if len(refs) < 2:
            raise ValueError("need at least two 10-Q filings")

        refs = sorted(refs, key=lambda r: r.period_end, reverse=True)   # newest first
        new = refs[0]

        if mode == "sequential":
            return new, refs[1]

        # yoy: find the filing that ends about one year before the newest one.
        one_year_ago = new.period_end - timedelta(days=364)
        for old in refs[1:]:
            days_off = abs((old.period_end - one_year_ago).days)
            if days_off <= 20:   # fiscal quarters can shift by a few days
                return new, old

        raise ValueError(f"no 10-Q about one year before {new.period_end}")

    @classmethod
    def extract_sections(cls, tenq) -> dict[str, str | None]:
        """Get the text of each section. None means the section was not found."""
        sections = {}
        for name, (part, item) in cls.SECTIONS.items():
            text = tenq.get_item_with_part(part, item) or ""
            text = text.strip()
            sections[name] = text if text else None
        return sections