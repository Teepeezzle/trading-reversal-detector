"""FUNDAMENTAL-FIRST backtest: fundamentals set direction, technical confirms at S/R.

User's refinement: instead of "trend-gated divergence, then check if fundamentals
agree" (confluence_debiased_backtest.py), REVERSE the order —
  1. the asset's fundamental trend (fundtrend, point-in-time) sets the allowed
     direction (BULLISH -> only longs, BEARISH -> only shorts, NEUTRAL -> no trade);
  2. take a regular V5 divergence in that direction that lands AT a DRS support
     (for longs) / resistance (for shorts) zone within 30d.

The difference vs the de-biased baseline: the chart-native 200-SMA TREND gate is
replaced by the FUNDAMENTAL gate, so trades where fundamentals are bullish but the
chart trend is not (previously excluded by aligned_only) are now INCLUDED.

To isolate what each gate buys, every divergence-at-S/R trade (gate OFF) is tagged
with BOTH fund_match (fundamental agrees with direction) and trend_aligned (close vs
200-SMA), and expectancy is reported as a 2x2. Fundamentals are point-in-time
(committed FRED/sentiment/funding + macro legs truncated to entry -> no look-ahead).

In-sample characterization only; small per-cell samples; partial fundamental
coverage. Run in GitHub Actions (yfinance). Prints tables; uploads xlsx.
"""
from __future__ import annotations
import bisect
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backtest"))

import confluence_backtest as CB          # build_frames, score, constants  # noqa: E402
import fundtrend as FT                    # noqa: E402
import fundamentals as FUND               # noqa: E402
from src.v5_divergence import (           # noqa: E402
    detect_divergences, attach_trade_levels, parse_tf_minutes,
)
from src.v5_confluence import drs_signals  # noqa: E402
from src.v5_divergence import fetch_ohlcv  # noqa: E402

from confluence_debiased_backtest import UNIVERSE, _align  # reuse the de-biased universe  # noqa: E402

DIV = dict(CB.DIV); DIV["aligned_only"] = False   # detect ALL regular divergences
SL_ATR, TP_ATR = CB.SL_ATR, CB.TP_ATR
R_WIN, R_LOSS = CB.R_WIN, CB.R_LOSS
ZONE_DAYS, BUF = CB.ZONE_DAYS, CB.BUF
LOOKBACK = CB.LOOKBACK


def collect(mode, cache, now, bundle, macro):
    """One pass: every divergence-at-S/R trade (no gate), tagged with fund + trend."""
    fcache: dict = {}

    def fbias(asset, et):
        ck = (asset, pd.Timestamp(et).normalize())
        if ck not in fcache:
            mkt = {k: (df[df.index <= et] if df is not None and not df.empty else None)
                   for k, df in macro.items()}
            try:
                fcache[ck] = FT.fundamental_trend(asset, et, bundle, mkt)["bias"]
            except Exception as exc:
                fcache[ck] = f"ERR:{type(exc).__name__}"
        return fcache[ck]

    trades = []
    for asset, spec in UNIVERSE.items():
        tk = spec["ticker"]; anchor = spec.get("anchor", "utc")
        frames = CB.build_frames(tk, anchor, cache, now)
        if not frames:
            continue
        drs = {"long": ([], []), "short": ([], [])}
        for tf, (frame, has_vol) in frames.items():
            lc, sc, atr = drs_signals(frame, has_vol)
            idx = frame.index; low = frame["Low"].to_numpy(); high = frame["High"].to_numpy()
            for i in range(len(frame)):
                if not np.isfinite(atr[i]) or atr[i] <= 0:
                    continue
                if lc[i]:
                    drs["long"][0].append(idx[i]); drs["long"][1].append(low[i] - 1.5 * atr[i])
                if sc[i]:
                    drs["short"][0].append(idx[i]); drs["short"][1].append(high[i] + 1.5 * atr[i])
        for d in ("long", "short"):
            order = np.argsort(drs[d][0])
            drs[d] = ([drs[d][0][k] for k in order], [drs[d][1][k] for k in order])

        for tf, (frame, _) in frames.items():
            sigs = detect_divergences(frame, asset, tk, tf, parse_tf_minutes(tf), DIV)
            sigs = attach_trade_levels(sigs, frame, int(DIV["atr_len"]), SL_ATR, TP_ATR)
            pos = {t: k for k, t in enumerate(frame.index)}
            for s in sigs:
                if s.stop is None or s.atr is None:
                    continue
                direction = "long" if s.direction == "BULL" else "short"
                T = s.confirm_time
                times, reds = drs[direction]
                k = bisect.bisect_right(times, T) - 1

                def price_ok(rv):
                    return (s.close <= rv + BUF * s.atr) if direction == "long" else (s.close >= rv - BUF * s.atr)

                red = None
                if mode == "latest":
                    if k >= 0 and (T - times[k]) <= pd.Timedelta(days=ZONE_DAYS) and price_ok(reds[k]):
                        red = reds[k]
                else:
                    kk = k
                    while kk >= 0 and (T - times[kk]) <= pd.Timedelta(days=ZONE_DAYS):
                        if price_ok(reds[kk]):
                            red = reds[kk]; break
                        kk -= 1
                if red is None:
                    continue
                i = pos[s.confirm_time]
                outcome, R, _, _ = CB.score(frame, i, direction, s.close, s.atr)
                entry_t = s.confirm_time + pd.Timedelta(minutes=parse_tf_minutes(tf))
                if entry_t < now - LOOKBACK:
                    continue
                side = "BUY" if direction == "long" else "SELL"
                bias = fbias(asset, entry_t)
                trend_up = s.close > s.sma
                trend_aligned = (direction == "long" and trend_up) or (direction == "short" and not trend_up)
                trades.append(dict(
                    asset=asset, tf=tf, side=side, entry_time=entry_t,
                    outcome=outcome, R=round(R, 3), fund_bias=bias,
                    fund_match=(_align(side, bias if bias in ("BULLISH", "BEARISH", "NEUTRAL") else "NEUTRAL") == "aligned"),
                    trend_aligned=bool(trend_aligned)))
        print(f"{asset:<8} rows={sum(1 for t in trades if t['asset']==asset)}", flush=True)
    return pd.DataFrame(trades)


def agg(sub):
    res = sub[sub.outcome != "OPEN"]
    return dict(n=len(sub),
                win_pct=round(100 * (res.outcome == "TP").mean(), 1) if len(res) else np.nan,
                expR=round(sub.R.mean(), 3) if len(sub) else np.nan,
                total_R=round(sub.R.sum(), 1))


def tbl(d, by, order=None):
    keys = order or sorted(d[by].unique())
    return pd.DataFrame([dict(**{by: k}, **agg(d[d[by] == k])) for k in keys if (d[by] == k).any()])


def main():
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    cache: dict = {}
    bundle = FUND.load_bundle()
    macro = {}
    for key, tk in FT.MKT_TICKERS.items():
        try:
            macro[key] = fetch_ohlcv(tk, "1d", "900d")
        except Exception:
            macro[key] = None
    (ROOT / "logs").mkdir(exist_ok=True)
    writer = pd.ExcelWriter(ROOT / "logs" / "confluence_fundfirst.xlsx", engine="openpyxl")
    print(f"FUND-FIRST backtest — {len(UNIVERSE)} assets, divergence@S/R gate OFF, "
          f"tagged by fund_match x trend_aligned, SL{SL_ATR}/TP{TP_ATR}, 730d\n")
    for mode, label in (("anyzone", "any-zone-30d"), ("latest", "live latest-band")):
        print(f"\n################ {label} ################")
        d = collect(mode, cache, now, bundle, macro)
        if d.empty:
            print("  no trades"); continue
        # 2x2: fund_match x trend_aligned
        cells = []
        for fm in (True, False):
            for ta in (True, False):
                sub = d[(d.fund_match == fm) & (d.trend_aligned == ta)]
                cells.append(dict(fund_match=fm, trend_aligned=ta, **agg(sub)))
        twobytwo = pd.DataFrame(cells)
        # headline slices
        fund_first = d[d.fund_match]                         # fundamentals agree (any trend)
        fund_trend = d[d.fund_match & d.trend_aligned]       # both gates (full stack)
        trend_only = d[d.trend_aligned]                      # de-biased baseline (any fund)
        allrows = d
        head = pd.DataFrame([
            dict(gate="ALL divergence@S/R (no gate)", **agg(allrows)),
            dict(gate="FUND-FIRST (fund agrees)", **agg(fund_first)),
            dict(gate="TREND-ONLY (baseline, any fund)", **agg(trend_only)),
            dict(gate="FUND+TREND (both gates)", **agg(fund_trend)),
            dict(gate="FUND agrees, trend does NOT", **agg(d[d.fund_match & ~d.trend_aligned])),
        ])
        print("\n  -- gate comparison (the headline) --"); print(head.to_string(index=False))
        print("\n  -- 2x2 fund_match x trend_aligned --"); print(twobytwo.to_string(index=False))
        ff_tf = tbl(fund_first, "tf", order=["15m", "30m", "45m", "1h", "2h", "3h", "4h"])
        ff_asset = tbl(fund_first, "asset").sort_values("total_R", ascending=False)
        ff_side = tbl(fund_first, "side", order=["BUY", "SELL"])
        print("\n  -- FUND-FIRST by timeframe --"); print(ff_tf.to_string(index=False))
        print("\n  -- FUND-FIRST by direction --"); print(ff_side.to_string(index=False))
        print("\n  -- FUND-FIRST by asset --"); print(ff_asset.to_string(index=False))
        sfx = "any" if mode == "anyzone" else "live"
        head.to_excel(writer, sheet_name=f"gates-{sfx}"[:31], index=False)
        twobytwo.to_excel(writer, sheet_name=f"2x2-{sfx}"[:31], index=False)
        ff_tf.to_excel(writer, sheet_name=f"ff_tf-{sfx}"[:31], index=False)
        ff_asset.to_excel(writer, sheet_name=f"ff_asset-{sfx}"[:31], index=False)
        d.to_excel(writer, sheet_name=f"all_rows-{sfx}"[:31], index=False)
    writer.close()
    print(f"\nWrote {ROOT/'logs'/'confluence_fundfirst.xlsx'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
