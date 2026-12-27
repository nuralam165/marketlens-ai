import os, json, time, csv
import requests
import pandas as pd

SYMBOL = os.environ.get("SYMBOL", "BTCUSDT")
INTERVAL = os.environ.get("INTERVAL", "5m")
HTF = os.environ.get("HTF", "1h")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
LOG_FILE = "signals_log.csv"
PROMPT = open("prompt.txt", encoding="utf-8").read()


def send_telegram(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        print("Telegram not configured"); return
    try:
        requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                      data={"chat_id": TG_CHAT_ID, "text": text}, timeout=15)
    except Exception as e:
        print("telegram error:", e)


def get_klines(interval, limit=300):
    r = requests.get("https://data-api.binance.vision/api/v3/klines",
                     params={"symbol": SYMBOL, "interval": interval, "limit": limit}, timeout=15)
    r.raise_for_status()
    cols = ["open_time","open","high","low","close","volume","close_time","qav","trades","tbb","tbq","ignore"]
    df = pd.DataFrame(r.json(), columns=cols)
    for c in ["open","high","low","close","volume"]:
        df[c] = df[c].astype(float)
    df["time"] = pd.to_datetime(df["open_time"], unit="ms")
    return df.iloc[:-1].reset_index(drop=True)


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def atr(df, n=14):
    pc = df["close"].shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()


def adx(df, n=14):
    up = df.high.diff(); dn = -df.low.diff()
    plus = ((up > dn) & (up > 0)) * up
    minus = ((dn > up) & (dn > 0)) * dn
    a = atr(df, n)
    pdi = 100 * plus.ewm(alpha=1/n, adjust=False).mean() / a
    mdi = 100 * minus.ewm(alpha=1/n, adjust=False).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return dx.ewm(alpha=1/n, adjust=False).mean()


def indicators(df):
    c = df["close"]
    df["ema20"] = c.ewm(span=20).mean()
    df["ema50"] = c.ewm(span=50).mean()
    df["macd"] = c.ewm(span=12).mean() - c.ewm(span=26).mean()
    df["macd_signal"] = df["macd"].ewm(span=9).mean()
    df["rsi14"] = rsi(c)
    df["adx14"] = adx(df)
    df["atr14"] = atr(df)
    return df


def rule_signal(df):
    c = df["close"]; i = -1
    if df["adx14"].iloc[i] < 20:
        return "NO TRADE", 0
    b = s = 0
    if df.ema20.iloc[i] > df.ema50.iloc[i]: b += 1
    else: s += 1
    if c.iloc[i] > df.ema50.iloc[i]: b += 1
    else: s += 1
    if df.macd.iloc[i] > df.macd_signal.iloc[i]: b += 1
    else: s += 1
    r = df.rsi14.iloc[i]
    if 50 < r < 70: b += 1
    elif 30 < r < 50: s += 1
    hh = df.high.iloc[-20:-1].max(); ll = df.low.iloc[-20:-1].min()
    if c.iloc[i] > hh: b += 1
    if c.iloc[i] < ll: s += 1
    if b >= 4 and b > s: return "BUY", b
    if s >= 4 and s > b: return "SELL", s
    return "NO TRADE", max(b, s)


def htf_trend():
    h = indicators(get_klines(HTF, 200))
    return "UP" if h.ema20.iloc[-1] > h.ema50.iloc[-1] and h.close.iloc[-1] > h.ema50.iloc[-1] else \
           "DOWN" if h.ema20.iloc[-1] < h.ema50.iloc[-1] and h.close.iloc[-1] < h.ema50.iloc[-1] else "SIDEWAYS"


def ask_gemini(df, trend):
    cols = ["time","open","high","low","close","volume","ema20","ema50","rsi14","macd","macd_signal","adx14","atr14"]
    rows = df[cols].tail(100).round(5).astype(str).values.tolist()
    payload = {"asset": SYMBOL, "timeframe": INTERVAL, "higher_timeframe_trend": trend,
               "upcoming_news": "unknown", "columns": cols, "candles": rows}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {"system_instruction": {"parts": [{"text": PROMPT}]},
            "contents": [{"parts": [{"text": json.dumps(payload)}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}}
    r = requests.post(url, headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
                      json=body, timeout=60)
    r.raise_for_status()
    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(txt)


def log(row):
    new = not os.path.exists(LOG_FILE)
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time","symbol","interval","rule","ai","price","reason","result"])
        w.writerow(row)


def main():
    send_telegram(f"বট চালু হয়েছে: {SYMBOL} {INTERVAL} (ডেমোতে পরীক্ষা করুন)")
    last = None
    while True:
        try:
            df = indicators(get_klines(INTERVAL))
            t = df["time"].iloc[-1]
            if t != last:
                last = t
                rule, score = rule_signal(df)
                price = df["close"].iloc[-1]
                ai = {"decision": "SKIPPED", "reason_bn": ""}
                if rule != "NO TRADE" and GEMINI_KEY:
                    ai = ask_gemini(df, htf_trend())
                print(t, SYMBOL, "rule:", rule, score, "ai:", ai.get("decision"))
                log([t, SYMBOL, INTERVAL, rule, ai.get("decision"), price, ai.get("reason_bn", ""), ""])
                if rule != "NO TRADE" and ai.get("decision") == rule:
                    send_telegram(
                        f"{rule} | {SYMBOL} {INTERVAL}\nPrice: {price}\nRule score: {score}/5\n"
                        f"Key level: {ai.get('key_level')}\nInvalidation: {ai.get('invalidation')}\n"
                        f"Expiry: {ai.get('expiry_minutes')} min\nকারণ: {ai.get('reason_bn')}\n\n"
                        "শুধু ডেমোতে পরীক্ষা করুন। এটি financial advice নয়।")
        except Exception as e:
            print("error:", e)
        time.sleep(20)


if __name__ == "__main__":
    main()
