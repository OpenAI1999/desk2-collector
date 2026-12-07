#!/usr/bin/env python3
"""Desk2 forward market-data collector. Research data collection only: NO trading,
NO API keys, public unauthenticated endpoints only. stdlib + requests."""
import json, os, sys, time, datetime as dt
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
NOW = dt.datetime.now(dt.timezone.utc)
TS = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
DAY = NOW.strftime("%Y-%m-%d")
DDIR = os.path.join(ROOT, "data", DAY)
SDIR = os.path.join(ROOT, "data", "state")
os.makedirs(DDIR, exist_ok=True); os.makedirs(SDIR, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "desk2-collector/1.0 (research only)"
TRACK_DAYS = 14
TOPN = 30
LOG = []

def jget(url, params=None, tries=2):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=15); r.raise_for_status(); return r.json()
        except Exception as e:
            last = e; time.sleep(1)
    raise last

def jpost(url, body):
    last = None
    for i in range(2):
        try:
            r = S.post(url, json=body, timeout=15); r.raise_for_status(); return r.json()
        except Exception as e:
            last = e; time.sleep(1)
    raise last

def append(name, rows):
    if not rows: return
    with open(os.path.join(DDIR, name), "a") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n")

def f(x):
    try: return float(x)
    except Exception: return None

def src(name):
    def deco(fn):
        def w(*a, **k):
            t0 = time.time()
            try:
                out = fn(*a, **k)
                LOG.append({"ts": TS, "src": name, "ok": True, "sec": round(time.time() - t0, 2)})
                return out
            except Exception as e:
                LOG.append({"ts": TS, "src": name, "ok": False, "err": repr(e)[:300], "sec": round(time.time() - t0, 2)})
                return None
        return w
    return deco

# ---------- a) spot premium ----------
@src("coinbase_spot")
def cb_spot():
    out = {}
    for pid in ("BTC-USD", "ETH-USD"):
        j = jget(f"https://api.exchange.coinbase.com/products/{pid}/ticker")
        out[pid] = {"px": f(j["price"]), "bid": f(j["bid"]), "ask": f(j["ask"]), "t": j.get("time")}
    return out

@src("okx_spot")
def okx_spot():
    out = {}
    for pid in ("BTC-USDT", "ETH-USDT", "USDT-USD"):
        try:
            j = jget("https://www.okx.com/api/v5/market/ticker", {"instId": pid})
            d = j["data"][0]; out[pid] = {"px": f(d["last"]), "bid": f(d["bidPx"]), "ask": f(d["askPx"])}
        except Exception:
            if pid != "USDT-USD": raise
    return out

@src("kraken_spot")
def kraken_spot():
    j = jget("https://api.kraken.com/0/public/Ticker", {"pair": "XBTUSDT,ETHUSDT,USDTZUSD,XBTUSD,ETHUSD"})
    if j.get("error"): raise RuntimeError(j["error"])
    m = {"XBTUSDT": "BTC-USDT", "ETHUSDT": "ETH-USDT", "USDTZUSD": "USDT-USD", "XXBTZUSD": "BTC-USD", "XETHZUSD": "ETH-USD"}
    out = {}
    for k, v in j["result"].items():
        key = m.get(k)
        if key: out[key] = {"px": f(v["c"][0]), "bid": f(v["b"][0]), "ask": f(v["a"][0])}
    return out

def collect_premium():
    cb, ok, kr = cb_spot(), okx_spot(), kraken_spot()
    row = {"ts": TS, "coinbase": cb, "okx": ok, "kraken": kr}
    for a in ("BTC", "ETH"):
        c = (cb or {}).get(f"{a}-USD", {}).get("px")
        for venue, d in (("okx", ok), ("kraken", kr)):
            if not d: continue
            u = d.get(f"{a}-USDT", {}).get("px")
            usd = (d.get("USDT-USD") or (kr or {}).get("USDT-USD") or {}).get("px")
            if c and u and usd:
                row[f"prem_{a}_{venue}_bp"] = round((c / (u * usd) - 1) * 1e4, 3)
            if c and u:
                row[f"prem_{a}_{venue}_rawusdt_bp"] = round((c / u - 1) * 1e4, 3)
    if cb or ok or kr: append("premium.jsonl", [row])

# ---------- b/c) perps ----------
def load_state():
    p = os.path.join(SDIR, "instruments.json")
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    return {"venues": {}}

@src("okx_perps")
def okx_perps():
    ins = jget("https://www.okx.com/api/v5/public/instruments", {"instType": "SWAP"})["data"]
    tick = {d["instId"]: d for d in jget("https://www.okx.com/api/v5/market/tickers", {"instType": "SWAP"})["data"]}
    oi = {d["instId"]: d for d in jget("https://www.okx.com/api/v5/public/open-interest", {"instType": "SWAP"})["data"]}
    fr = {d["instId"]: d for d in jget("https://www.okx.com/api/v5/public/funding-rate", {"instId": "ANY"})["data"]}
    recs = {}
    for i in ins:
        if i.get("state") != "live": continue
        iid = i["instId"]; t = tick.get(iid, {}); o = oi.get(iid, {}); fd = fr.get(iid, {})
        ctval = f(i.get("ctVal")); last = f(t.get("last"))
        recs[iid] = {
            "listTime": int(i["listTime"]) if i.get("listTime") else None,
            "px": last, "vol24_ccy": f(t.get("volCcy24h")),
            "oi_usd": f(o.get("oiUsd")),
            "fund": f(fd.get("fundingRate")), "next_fund": f(fd.get("nextFundingRate")),
            "fund_time": int(fd["fundingTime"]) if fd.get("fundingTime") else None,
            "quote": i.get("settleCcy"), "ctType": i.get("ctType"),
        }
        # notional 24h volume (USDT-margined: ccy vol * px)
        if recs[iid]["vol24_ccy"] and last and i.get("ctType") == "linear":
            recs[iid]["vol24_usd"] = recs[iid]["vol24_ccy"] * last
    return recs

@src("hl_perps")
def hl_perps():
    j = jpost("https://api.hyperliquid.xyz/info", {"type": "metaAndAssetCtxs"})
    uni, ctx = j[0]["universe"], j[1]
    recs = {}
    for u, c in zip(uni, ctx):
        if u.get("isDelisted"): continue
        recs[u["name"]] = {
            "px": f(c.get("markPx")), "mid": f(c.get("midPx")), "oracle": f(c.get("oraclePx")),
            "fund": f(c.get("funding")), "oi_coin": f(c.get("openInterest")),
            "oi_usd": (f(c.get("openInterest")) or 0) * (f(c.get("markPx")) or 0),
            "vol24_usd": f(c.get("dayNtlVlm")), "premium": f(c.get("premium")),
        }
    return recs

def collect_perps():
    state = load_state()
    nowms = int(time.time() * 1000)
    venues = {"okx": okx_perps(), "hl": hl_perps()}
    top_rows, new_rows, event_rows = [], [], []
    for v, recs in venues.items():
        if recs is None: continue
        vs = state["venues"].setdefault(v, {"bootstrapped": False, "inst": {}})
        first_run = not vs["bootstrapped"]
        for iid, r in recs.items():
            e = vs["inst"].get(iid)
            if e is None:
                e = {"first_seen": TS, "first_seen_ms": nowms, "bootstrap": first_run,
                     "listTime": r.get("listTime"), "first_px": r.get("px")}
                vs["inst"][iid] = e
                if not first_run:
                    event_rows.append({"ts": TS, "venue": v, "inst": iid, "event": "new_listing", "listTime": r.get("listTime"), "px": r.get("px"), "oi_usd": r.get("oi_usd"), "fund": r.get("fund")})
        vs["bootstrapped"] = True
        gone = [k for k in vs["inst"] if k not in recs and not vs["inst"][k].get("gone")]
        for k in gone:
            vs["inst"][k]["gone"] = TS
            event_rows.append({"ts": TS, "venue": v, "inst": k, "event": "delisted_or_missing"})
        # top-N by 24h USD volume, plus BTC/ETH
        def vol(k): return recs[k].get("vol24_usd") or 0
        pool = [k for k in recs if (v != "okx" or recs[k].get("ctType") == "linear" or k.startswith(("BTC-", "ETH-")))]
        top = sorted(pool, key=vol, reverse=True)[:TOPN]
        for must in (("BTC-USDT-SWAP", "ETH-USDT-SWAP") if v == "okx" else ("BTC", "ETH")):
            if must in recs and must not in top: top.append(must)
        for k in top:
            top_rows.append({"ts": TS, "venue": v, "inst": k, **{a: b for a, b in recs[k].items() if b is not None and a in ("px", "fund", "oi_usd", "vol24_usd", "next_fund")}})
        # new-listing tracking: seen as new (non-bootstrap) or OKX listTime within TRACK_DAYS
        for k, r in recs.items():
            e = vs["inst"][k]
            ref_ms = r.get("listTime") or e["first_seen_ms"]
            recent_okx = v == "okx" and r.get("listTime") and (nowms - r["listTime"]) < TRACK_DAYS * 86400e3
            if (not e["bootstrap"] and (nowms - e["first_seen_ms"]) < TRACK_DAYS * 86400e3) or recent_okx:
                new_rows.append({"ts": TS, "venue": v, "inst": k, "age_h": round((nowms - ref_ms) / 3.6e6, 3),
                                 "first_seen": e["first_seen"], "boot": e["bootstrap"], **{a: b for a, b in r.items() if b is not None and a != "listTime"}})
    sp = os.path.join(SDIR, "instruments.json")
    new_txt = json.dumps(state, separators=(",", ":"), sort_keys=True)
    old_txt = open(sp).read() if os.path.exists(sp) else ""
    if new_txt != old_txt: open(sp, "w").write(new_txt)
    if NOW.minute % 30 < 10 or os.environ.get("FORCE_TOP"): append("perp_top.jsonl", top_rows)
    append("newlist.jsonl", new_rows); append("listing_events.jsonl", event_rows)
    # append("newlist.jsonl", new_rows); append("listing_events.jsonl", event_rows)

# ---------- d) book depth ----------
def book_stats(bids, asks):
    bb, ba = float(bids[0][0]), float(asks[0][0]); mid = (bb + ba) / 2
    out = {"bid": bb, "ask": ba, "spread_bp": round((ba - bb) / mid * 1e4, 4)}
    for pct in (1,):
        lo, hi = mid * (1 - pct / 100), mid * (1 + pct / 100)
        out["bid_depth_usd_1pct"] = round(sum(float(p) * float(q) for p, q, *_ in bids if float(p) >= lo), 0)
        out["ask_depth_usd_1pct"] = round(sum(float(p) * float(q) for p, q, *_ in asks if float(p) <= hi), 0)
        out["covered_1pct"] = float(bids[-1][0]) <= lo and float(asks[-1][0]) >= hi
    return out

@src("okx_depth")
def okx_depth():
    out = {}
    for pid in ("BTC-USDT", "ETH-USDT"):
        d = jget("https://www.okx.com/api/v5/market/books", {"instId": pid, "sz": 400})["data"][0]
        out[pid] = book_stats(d["bids"], d["asks"])
    return out

@src("kraken_depth")
def kraken_depth():
    out = {}
    for pid, k in (("BTC-USD", "XBTUSD"), ("ETH-USD", "ETHUSD")):
        j = jget("https://api.kraken.com/0/public/Depth", {"pair": k, "count": 500})
        if j.get("error"): raise RuntimeError(j["error"])
        d = list(j["result"].values())[0]
        out[pid] = book_stats(d["bids"], d["asks"])
    return out

@src("coinbase_depth")
def cb_depth():
    out = {}
    for pid in ("BTC-USD", "ETH-USD"):
        d = jget(f"https://api.exchange.coinbase.com/products/{pid}/book", {"level": 2})
        out[pid] = book_stats(d["bids"], d["asks"])
    return out

def collect_depth():
    rows = []
    for venue, fn in (("okx", okx_depth), ("kraken", kraken_depth), ("coinbase", cb_depth)):
        r = fn()
        if r:
            for pid, st in r.items(): rows.append({"ts": TS, "venue": venue, "pair": pid, **st})
    append("depth.jsonl", rows)

def main():
    for fn in (collect_premium, collect_perps, collect_depth):
        try: fn()
        except Exception as e: LOG.append({"ts": TS, "src": fn.__name__, "ok": False, "err": repr(e)[:300]})
    append("runs.jsonl", LOG)
    bad = [l for l in LOG if not l["ok"]]
    print(f"{TS} sources ok={len(LOG)-len(bad)} fail={len(bad)}")
    for l in bad: print("FAIL", l["src"], l.get("err"))
    return 0

if __name__ == "__main__":
    sys.exit(main())
