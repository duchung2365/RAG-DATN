"""BudgetGate: one daily token cap per channel for every paid request (chat/embedding/judge).

reserve() runs before each provider request (telemetry.before_request) inside BEGIN IMMEDIATE,
so requests already in flight in other sessions count against the cap. settle() replaces the
reservation with the provider's reported usage; when usage is unknown the full reservation is
kept (never counted as zero). Not an absolute hard cap: a request already sent cannot be
recalled, and a provider may bill more than the estimate.
"""

from datetime import datetime, timezone
import json
from pathlib import Path

from errors import BudgetExceeded

CONFIG = Path(__file__).resolve().parents[2] / "product" / "PRODUCT_BUDGET.json"
DEFAULT_CAPS = {"qa": 300_000, "product": 0}
BUDGET_STOP_ANSWER = (
    "Đã chạm trần ngân sách AI trong ngày nên chưa gửi thêm yêu cầu. "
    "Đây là giới hạn chi phí, không phải do thiếu tài liệu. Bạn vẫn có thể tìm tài liệu khi tắt AI."
)


def daily_caps():
    try:
        caps = json.loads(CONFIG.read_text(encoding="utf-8"))["daily_caps_tokens"]
        return {k: int(v) for k, v in caps.items()}
    except (OSError, ValueError, KeyError, TypeError):
        return dict(DEFAULT_CAPS)


def total_caps():
    """Optional cap over all days per channel ("total_caps_tokens"); absent = no total cap."""
    try:
        caps = json.loads(CONFIG.read_text(encoding="utf-8")).get("total_caps_tokens", {})
        return {k: int(v) for k, v in caps.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def today(clock=None):
    return (clock or (lambda: datetime.now(timezone.utc)))().strftime("%Y-%m-%d")


class BudgetGate:
    def __init__(self, store, channel, cap_tokens=None, clock=None, total_cap_tokens=None):
        self.connection = store.connection
        self.channel = channel
        self.cap = daily_caps().get(channel, 0) if cap_tokens is None else int(cap_tokens)
        self.total_cap = (
            total_caps().get(channel) if total_cap_tokens is None else int(total_cap_tokens)
        )
        self.clock = clock
        self.pending = []  # (kind, date, estimate) in request order
        self.stopped = False

    def _row(self, date):
        self.connection.execute(
            "INSERT OR IGNORE INTO usage_daily(date_utc,channel) VALUES(?,?)", (date, self.channel)
        )
        return self.connection.execute(
            "SELECT * FROM usage_daily WHERE date_utc=? AND channel=?", (date, self.channel)
        ).fetchone()

    def usage(self, date=None):
        row = self.connection.execute(
            "SELECT * FROM usage_daily WHERE date_utc=? AND channel=?",
            (date or today(self.clock), self.channel),
        ).fetchone()
        used = (row["settled_tokens"] + row["reserved_tokens"]) if row else 0
        remaining = self.cap - used
        if self.total_cap is not None:
            remaining = min(remaining, self.total_cap - self.total_used())
        return dict(
            channel=self.channel,
            cap=self.cap,
            used=used,
            remaining=max(remaining, 0),
            requests=row["requests"] if row else 0,
            unknown_usage=row["unknown_usage_count"] if row else 0,
            stopped=row["stopped_count"] if row else 0,
            total_cap=self.total_cap,
            total_used=self.total_used(),
        )

    def total_used(self):
        """Settled plus in-flight tokens of this channel over every day."""
        return self.connection.execute(
            "SELECT COALESCE(SUM(settled_tokens+reserved_tokens),0) FROM usage_daily "
            "WHERE channel=?",
            (self.channel,),
        ).fetchone()[0]

    def can_start(self, tokens):
        return self.usage()["remaining"] >= tokens

    def reserve(self, kind, estimate):
        estimate = max(int(estimate or 0), 1)
        date = today(self.clock)
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._row(date)
            over_total = (
                self.total_cap is not None and self.total_used() + estimate > self.total_cap
            )
            if row["settled_tokens"] + row["reserved_tokens"] + estimate > self.cap or over_total:
                self.connection.execute(
                    "UPDATE usage_daily SET stopped_count=stopped_count+1 "
                    "WHERE date_utc=? AND channel=?",
                    (date, self.channel),
                )
                self.connection.commit()
                self.stopped = True
                scope = "tong" if over_total else "ngay"
                raise BudgetExceeded(f"Vuot tran ngan sach {scope} cua kenh {self.channel}")
            self.connection.execute(
                "UPDATE usage_daily SET reserved_tokens=reserved_tokens+?, requests=requests+1 "
                "WHERE date_utc=? AND channel=?",
                (estimate, date, self.channel),
            )
            self.connection.commit()
        except BudgetExceeded:
            raise
        except Exception:
            self.connection.rollback()
            raise
        self.pending.append((kind, date, estimate))

    def settle(self, kind, usage):
        """usage: telemetry.normalize_usage(...) or None when the provider reported none."""
        index = next((n for n, p in enumerate(self.pending) if p[0] == kind), None)
        if index is None:
            return
        _, date, estimate = self.pending.pop(index)
        total = None
        if usage:
            total = usage.get("total")
            if total is None and usage.get("input") is not None:
                total = usage["input"] + (usage.get("output") or 0)
        unknown = total is None
        actual = estimate if unknown else total
        with self.connection:
            self.connection.execute(
                "UPDATE usage_daily SET reserved_tokens=MAX(reserved_tokens-?,0), "
                "settled_tokens=settled_tokens+?, unknown_usage_count=unknown_usage_count+? "
                "WHERE date_utc=? AND channel=?",
                (estimate, actual, int(unknown), date, self.channel),
            )

    def release_pending(self):
        """Reservations never settled (crash between send and record) are charged in full."""
        while self.pending:
            self.settle(self.pending[0][0], None)
