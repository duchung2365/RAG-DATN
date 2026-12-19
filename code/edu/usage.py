"""Usage dashboard data: daily gate totals and per-run ledger totals. No price table is
filled in (RESEARCH_BUDGET/PRODUCT_BUDGET), so nothing is converted to money."""

from edu.budget import daily_caps


def daily(store, days=14):
    caps = daily_caps()
    return [
        dict(r, cap=caps.get(r["channel"], 0), used=r["settled_tokens"] + r["reserved_tokens"])
        for r in store.connection.execute(
            "SELECT * FROM usage_daily WHERE date_utc >= date('now', ?) "
            "ORDER BY date_utc DESC, channel",
            (f"-{days} day",),
        )
    ]


def runs(store, days=14):
    """Per-day QA runs: how many carried a ledger, and the tokens those ledgers recorded."""
    return [
        dict(r)
        for r in store.connection.execute(
            """SELECT date(created_at) AS day, COUNT(*) AS runs,
            SUM(json_extract(result_json,'$.ledger_totals') IS NOT NULL) AS with_ledger,
            COALESCE(SUM(json_extract(result_json,'$.ledger_totals.chat_input_tokens')),0)
              AS chat_input,
            COALESCE(SUM(json_extract(result_json,'$.ledger_totals.chat_output_tokens')),0)
              AS chat_output,
            COALESCE(SUM(json_extract(result_json,'$.ledger_totals.embedding_tokens')),0)
              AS embedding,
            COALESCE(SUM(json_extract(result_json,'$.ledger_totals.usage_missing')),0)
              AS usage_missing
            FROM query_runs WHERE created_at >= date('now', ?)
            GROUP BY day ORDER BY day DESC""",
            (f"-{days} day",),
        )
    ]
