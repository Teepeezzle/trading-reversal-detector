# DAILY_SIGNALS — live output (top 5 max, ranked by expectancy)

Nothing trades unless it appears here. Empty is valid: "no trades today" is a real output.
Generated pre-dawn by the `briefing` workflow (Phase 6+). Until a validated candidate
exists, this stays empty by design.


## Briefing 2026-12-31
**No trades today.** No validated candidate exists yet (Phases 3–9 found 0 MTC-significant edges); an empty list is the honest output. The event-risk calendar below is live.

### Event-risk calendar (next 14 days — 28 official FXMacroData times, rest projected)
| event | class | next (UTC) | source |
|---|---|---|---|
| treasury_auction | forex_macro | 2026-12-31 05:00 | official |
| treasury_auction | forex_macro | 2026-12-31 05:00 | official |
| treasury_auction | forex_macro | 2027-01-04 05:00 | official |
| treasury_auction | forex_macro | 2027-01-04 05:00 | official |
| speech | forex_macro | 2027-01-04 13:00 | official |
| speech | forex_macro | 2027-01-04 19:30 | official |
| treasury_auction | forex_macro | 2027-01-05 05:00 | official |
| job_openings | forex_macro | 2027-01-05 15:00 | official |
| treasury_auction | forex_macro | 2027-01-06 05:00 | official |
| speech | forex_macro | 2027-01-06 14:25 | official |
| CrudeInventories ⚠high | oil | 2027-01-06 14:30 ~ | projected |
| speech | forex_macro | 2027-01-06 22:00 | official |
| treasury_auction | forex_macro | 2027-01-07 05:00 | official |
| treasury_auction | forex_macro | 2027-01-07 05:00 | official |
| trade_balance | forex_macro | 2027-01-07 13:30 | official |
| speech | forex_macro | 2027-01-07 17:00 | official |
| non_farm_payrolls ⚠high | forex_macro | 2027-01-08 13:30 | official |
| unemployment ⚠high | forex_macro | 2027-01-08 13:30 | official |
| average_hourly_earnings ⚠high | forex_macro | 2027-01-08 13:30 | official |
| consumer_confidence | forex_macro | 2027-01-08 16:00 | official |
| treasury_auction | forex_macro | 2027-01-11 05:00 | official |
| treasury_auction | forex_macro | 2027-01-11 05:00 | official |
| treasury_auction | forex_macro | 2027-01-11 05:00 | official |
| treasury_auction | forex_macro | 2027-01-12 05:00 | official |
| treasury_auction ⚠high | forex_macro | 2027-01-12 05:00 | official |
| treasury_auction ⚠high | forex_macro | 2027-01-13 05:00 | official |
| treasury_auction | forex_macro | 2027-01-13 05:00 | official |
| inflation ⚠high | forex_macro | 2027-01-13 13:30 | official |
| core_inflation ⚠high | forex_macro | 2027-01-13 13:30 | official |

_Per-signal briefing (once candidates are live): `news: <tag>; next event risk: <event ~date>` — see brief_for_signal(). No new intraday entry within 30 min of a ⚠high event; no holding a fresh position through one without a logged reason (D-021 §3)._

---

## 2026-10-01
**No trades today.** — No validated candidate exists yet; the project is at Phase 1 (data
foundation). An empty list is the correct, honest output at this stage.

---

### Output format (populated once candidates are live)

| Symbol | Asset | Dir | Setup | Entry | Stop | Target | R:R | Horizon | Invalidation | Confidence | Historical stats |
|--------|-------|-----|-------|-------|------|--------|-----|---------|--------------|------------|------------------|

For each signal, also record:
- **Regime context** (trend/range, vol state, risk-on/off).
- **Why now** (the exact condition that just triggered).
- **Early-exit condition** (the specific thing that voids the thesis before stop/target).
- **News context + event risk** (standing rule D-021 / NEWS_LAYER.md §9): the news-context tag for the
  trade, and any scheduled high-impact event that could invalidate it before its target horizon
  (e.g. "CPI in 2h — no new entry", "post-FOMC risk-off tag").

Ranking: by **expectancy**, not chart aesthetics. Horizon ∈ {intraday, swing(≤5d)}.
All levels net-of-cost aware. Intraday signals assume same-session exit; swing ≤5 trading days hard.
