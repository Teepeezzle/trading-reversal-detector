"""DE-BIASED confluence backtest + fundamental-alignment split.

Why this exists: the live v5_confluence_scanner.yaml universe is pruned and
direction-restricted to the asset x direction combos that were POSITIVE in the
2-year study, so re-running on it re-discovers the winners (selection bias). This
script instead runs the SAME confluence logic on the FULL board universe (all 29
cards) in BOTH directions, so the expectancy is not selected-on. It then tags
each trade with the asset's fundamental trend (fundtrend) as-of the entry, point-
in-time (no look-ahead), and slices expectancy by technical-only vs
technical+fundamental alignment.

It reuses confluence_backtest.py's exact logic by overriding its ASSETS universe,
so the trigger/DRS/scoring are byte-identical to the live-logic backtest. Only the
universe (de-biased) and the fundamental tag are added.

Honesty: this is an IN-SAMPLE characterization, not a verdict. Per-cell samples
are small (the setup fires ~30x/yr/asset); a real edge verdict needs the
out-of-sample forward log. Fundamental coverage is partial (many FX crosses map
to NEUTRAL / insufficient data).

Run in GitHub Actions (needs yfinance). Outputs logs/confluence_debiased.xlsx and
prints compact tables to stdout.
"""
from __future__ import annotations
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backtest"))

import confluence_backtest as CB          # reuse the exact live-logic backtest  # noqa: E402
import fundtrend as FT                    # per-asset fundamental trend          # noqa: E402
import fundamentals as FUND               # committed point-in-time archives     # noqa: E402
from src.v5_divergence import fetch_ohlcv  # noqa: E402

# ---- Full board universe, BOTH directions (de-biased) ----
SCANNER = yaml.safe_load((ROOT / "config" / "v5_confluence_scanner.yaml").read_text("utf-8"))["assets"]
# WATCHLIST mirrors dashboard_data.py (board display-only cards). {name: (ticker, anchor)}
WATCHLIST = {
    "EURNZD": ("EURNZD=X", "ny17"), "AUDJPY": ("AUDJPY=X", "ny17"), "GBPAUD": ("GBPAUD=X", "ny17"),
    "USDCAD": ("USDCAD=X", "ny17"), "EURJPY": ("EURJPY=X", "ny17"), "NZDUSD": ("NZDUSD=X", "ny17"),
    "EURGBP": ("EURGBP=X", "ny17"), "GBPNZD": ("GBPNZD=X", "ny17"), "GBPJPY": ("GBPJPY=X", "ny17"),
    "USDNGN": ("USDNGN=X", "ny17"), "AVAXUSD": ("AVAX-USD", "utc"), "SOLUSD": ("SOL-USD", "utc"),
    "XRPUSD": ("XRP-USD", "utc"), "XAGUSD": ("SI=F", "ny17"), "XTIUSD": ("CL=F", "ny17"),
    "XBRUSD": ("BZ=F", "ny17"), "US30USD": ("YM=F", "ny17"), "EUSTX50": ("^STOXX50E", "ny17"),
    "DXY": ("DX-Y.NYB", "ny17"),
}
UNIVERSE = {}
for name, spec in SCANNER.items():
    UNIVERSE[name] = {"ticker": spec["ticker"], "anchor": spec.get("anchor", "utc"), "dirs": ["buy", "sell"]}
for name, (tk, anc) in WATCHLIST.items():
    UNIVERSE.setdefault(name, {"ticker": tk, "anchor": anc, "dirs": ["buy", "sell"]})

CB.ASSETS = UNIVERSE   # monkeypatch: de-biased universe into the live-logic backtest


def _align(side: str, bias: str) -> str:
    bull = bias == "BULLISH"
    bear = bias == "BEARISH"
    if side == "BUY":
        return "aligned" if bull else "counter" if bear else "neutral"
    return "aligned" if bear else "counter" if bull else "neutral"


def tag_fundamentals(d: pd.DataFrame) -> pd.DataFrame:
    """Add fund_bias / fund_align per trade, computed as-of entry (no look-ahead):
    committed point-in-time FRED/sentiment/funding + macro market series truncated
    to entry time."""
    bundle = FUND.load_bundle()
    macro = {}
    for key, tk in FT.MKT_TICKERS.items():
        try:
            macro[key] = fetch_ohlcv(tk, "1d", "900d")
        except Exception:
            macro[key] = None
    cache: dict = {}
    biases, aligns = [], []
    for _, r in d.iterrows():
        et = pd.Timestamp(r["entry_time"])
        ck = (r["asset"], et.normalize())
        if ck not in cache:
            mkt = {k: (df[df.index <= et] if df is not None and not df.empty else None)
                   for k, df in macro.items()}
            try:
                cache[ck] = FT.fundamental_trend(r["asset"], et, bundle, mkt)["bias"]
            except Exception as exc:
                cache[ck] = f"ERR:{type(exc).__name__}"
        bias = cache[ck]
        biases.append(bias)
        aligns.append(_align(r["side"], bias if bias in ("BULLISH", "BEARISH", "NEUTRAL") else "NEUTRAL"))
    d = d.copy()
    d["fund_bias"] = biases
    d["fund_align"] = aligns
    return d


def agg(sub: pd.DataFrame) -> dict:
    res = sub[sub.outcome != "OPEN"]
    return dict(n=len(sub),
                win_pct=round(100 * (res.outcome == "TP").mean(), 1) if len(res) else np.nan,
                expR=round(sub.R.mean(), 3) if len(sub) else np.nan,
                total_R=round(sub.R.sum(), 1))


def table(d: pd.DataFrame, by: str, order=None) -> pd.DataFrame:
    keys = order or sorted(d[by].unique())
    return pd.DataFrame([dict(**{by: k}, **agg(d[d[by] == k])) for k in keys if (d[by] == k).any()])


def main() -> int:
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    cache: dict = {}
    (ROOT / "logs").mkdir(exist_ok=True)
    writer = pd.ExcelWriter(ROOT / "logs" / "confluence_debiased.xlsx", engine="openpyxl")
    print(f"DE-BIASED confluence backtest — {len(UNIVERSE)} assets, BOTH directions, "
          f"SL{CB.SL_ATR}/TP{CB.TP_ATR}, 730d by entry\n")
    for mode, label in (("anyzone", "any-zone-30d (richer sample)"), ("latest", "live latest-band (strict)")):
        print(f"\n################ {label} ################")
        d = CB.run(mode, cache, now)
        if d.empty:
            print("  no trades"); continue
        d = tag_fundamentals(d)
        # headline
        print(f"\n[{label}] OVERALL (de-biased, all {len(UNIVERSE)} assets both dirs):")
        print("  ", agg(d))
        cov = d["fund_bias"].apply(lambda b: b if b in ("BULLISH", "BEARISH", "NEUTRAL") else "ERR/other").value_counts().to_dict()
        print("  fundamental coverage:", cov)
        t_align = table(d, "fund_align", order=["aligned", "counter", "neutral"])
        t_tf = table(d, "tf", order=["15m", "30m", "45m", "1h", "2h", "3h", "4h"])
        t_side = table(d, "side", order=["BUY", "SELL"])
        t_asset = table(d, "asset").sort_values("total_R", ascending=False)
        print("\n  -- by FUNDAMENTAL alignment (the headline) --"); print(t_align.to_string(index=False))
        print("\n  -- by timeframe --"); print(t_tf.to_string(index=False))
        print("\n  -- by direction --"); print(t_side.to_string(index=False))
        print("\n  -- by asset (sorted) --"); print(t_asset.to_string(index=False))
        sfx = "any" if mode == "anyzone" else "live"
        for nm, tb in (("overall", pd.DataFrame([agg(d)])), ("by_fund_align", t_align),
                       ("by_tf", t_tf), ("by_side", t_side), ("by_asset", t_asset)):
            tb.to_excel(writer, sheet_name=f"{nm}-{sfx}"[:31], index=False)
        d.to_excel(writer, sheet_name=f"all_trades-{sfx}"[:31], index=False)
    writer.close()
    print(f"\nWrote {ROOT/'logs'/'confluence_debiased.xlsx'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
