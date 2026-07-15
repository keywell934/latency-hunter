#!/usr/bin/env python3
"""
KOL Alpha Tracker — VPS SG Edition
Monitor Tier S+A KOL list via xurl, detect CA + keywords, alert Telegram.

Chains: Solana, Base, ETH, BSC
"""

import json, subprocess, time, re, os, sys
from datetime import datetime, timezone

# ── CONFIG ──────────────────────────────────────────────
LIST_ID = "2077187223133540684"
POLL_INTERVAL = 30  # seconds (X API rate: 18k req/15min, safe)
SEEN_CACHE = "/home/ubuntu/.kol_tracker_seen.json"
TELEGRAM_ALERT_FILE = "/home/ubuntu/.kol_alerts.json"

# ── CHAIN CA PATTERNS ──────────────────────────────────
PATTERNS = {
    "SOL":  r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b",        # Solana base58
    "ETH":  r"\b0x[a-fA-F0-9]{40}\b",                   # Ethereum
    "BSC":  r"\b0x[a-fA-F0-9]{40}\b",                   # BSC (same format, multi flag)
    "BASE": r"\b0x[a-fA-F0-9]{40}\b",                    # Base (same format, multi flag)
}

# Separate ETH/BASE/BSC by keyword context
CHAIN_CONTEXT = {
    "BASE": [r"(?i)base\b", r"(?i)basescan", r"(?i)arbinauts"],
    "BSC":  [r"(?i)bsc\b", r"(?i)bscscan", r"(?i)bnb\b", r"(?i)pancakeswap"],
    "SOL":  [r"(?i)solana\b", r"(?i)sol\b", r"(?i)dexscreener.*sol", r"(?i)jupiter"],
    "ETH":  [r"(?i)ethereum\b", r"(?i)uniswap", r"(?i)eth\b"],
}

# ── TRIGGER KEYWORDS ───────────────────────────────────
HIGH_PRIO_KEYWORDS = [
    # Instant buy signal
    r"(?i)\bbuy\b",
    r"(?i)\bape\b",
    r"(?i)\bmoon\b",
    r"(?i)\bpump\b",
    r"(?i)\bsend\b.*\bnow\b",
    r"(?i)\baccumulate?\b",
    r"(?i)\bposition\b",
    r"(?i)\bentry\b",
]

MED_PRIO_KEYWORDS = [
    r"(?i)\bgem\b",
    r"(?i)\bsleeper\b",
    r"(?i)\bearly\b",
    r"(?i)\bmcap\b.*\b\d+[kK]\b",
    r"(?i)\bdev\b.*\bbased?\b",
    r"(?i)\bfair\b.*\blaunch\b",
    r"(?i)\binsider\b",
]

# Skip known noise tokens
SKIP_TOKENS = {
    "USDC", "USDT", "ETH", "BTC", "SOL", "BNB", "DAI", "WBTC", "WETH",
    # Solana native mints (false positives)
    "So11111111111111111111111111111111111111112",  # WSOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC (SPL)
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT (SPL)
    "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",   # mSOL
    "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yWr8UuoFUJHJ",  # JitoSOL
    "7vfCXTQXpjKPQHw6jVkXWYzKqF6oJKNnHvzGaxdHbRPV",  # PYUSD
}


def load_seen():
    if os.path.exists(SEEN_CACHE):
        with open(SEEN_CACHE) as f:
            return json.load(f)
    return {"tweets": [], "cas": {}}

def save_seen(data):
    with open(SEEN_CACHE, "w") as f:
        json.dump(data, f)

def xurl_cmd(args):
    """Run xurl, return parsed JSON."""
    result = subprocess.run(
        ["xurl"] + args,
        capture_output=True, text=True, timeout=20
    )
    try:
        return json.loads(result.stdout)
    except:
        return {"error": result.stdout[:200]}

def fetch_list_tweets(since_id=None):
    """Poll list tweets. Optional since_id for delta."""
    url = f"/2/lists/{LIST_ID}/tweets"
    params = [
        "-H", "tweet.fields=created_at,text,author_id,entities",
        "-H", "expansions=author_id",
        "-H", "user.fields=username",
        "-H", "max_results=50"
    ]
    if since_id:
        params += ["-d", f'{{"since_id":"{since_id}"}}']
    
    # Use raw API for flexibility
    result = subprocess.run(
        ["xurl", url] + params,
        capture_output=True, text=True, timeout=20
    )
    try:
        return json.loads(result.stdout)
    except:
        return {"error": result.stdout[:200]}

def detect_chain(text, ca):
    """Guess chain from context in tweet text."""
    # Explicit mentions
    for chain, patterns in CHAIN_CONTEXT.items():
        for pat in patterns:
            if re.search(pat, text):
                return chain

    # Fallback: SOL pattern is unique enough
    if re.match(r"^[1-9A-HJ-NP-Za-km-z]+$", ca):
        return "SOL"
    # 0x pattern → check context, default ETH
    if text and re.search(r"(?i)base\b", text):
        return "BASE"
    if text and re.search(r"(?i)bsc\b|bnb\b", text):
        return "BSC"
    return "ETH"

def extract_patterns(text, author, tweet_id):
    """Extract CAs and keywords from tweet."""
    results = []
    
    # Find CA patterns
    for chain, pattern in PATTERNS.items():
        for match in re.finditer(pattern, text):
            ca = match.group(0)
            if ca.upper() in SKIP_TOKENS or ca.lower() in SKIP_TOKENS:
                continue
            detected_chain = detect_chain(text, ca)
            # For generic 0x patterns, only report if chain context matches
            if chain in ("ETH", "BSC", "BASE"):
                if detected_chain != chain:
                    continue
            
            results.append({
                "type": "ca",
                "chain": detected_chain,
                "ca": ca,
                "author": author,
                "tweet_id": tweet_id,
                "snippet": text[:200]
            })
    
    # Check keywords
    all_keywords = HIGH_PRIO_KEYWORDS + MED_PRIO_KEYWORDS
    for keyword in all_keywords:
        if re.search(keyword, text):
            prio = "HIGH" if keyword in HIGH_PRIO_KEYWORDS else "MED"
            results.append({
                "type": "keyword",
                "priority": prio,
                "keyword": keyword,
                "author": author,
                "tweet_id": tweet_id,
                "snippet": text[:200]
            })
    
    return results


def send_telegram_alert(hits):
    """Write alerts to JSON file for processing."""
    alerts = []
    if os.path.exists(TELEGRAM_ALERT_FILE):
        with open(TELEGRAM_ALERT_FILE) as f:
            alerts = json.load(f)
    
    alerts.extend(hits)
    
    # Keep last 100
    alerts = alerts[-100:]
    
    with open(TELEGRAM_ALERT_FILE, "w") as f:
        json.dump(alerts, f, indent=2)


def main():
    data = load_seen()
    last_id = data.get("last_tweet_id", None)
    
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}] Polling list {LIST_ID}...")
    
    tweets = fetch_list_tweets(since_id=last_id)
    
    if "error" in tweets:
        print(f"  ❌ API error: {tweets.get('error', tweets)}")
        return
    
    tweet_list = tweets.get("data", [])
    users = {u["id"]: u["username"] for u in tweets.get("includes", {}).get("users", [])}
    
    if not tweet_list:
        print("  No new tweets")
        return
    
    new_highest_id = tweet_list[0]["id"]
    all_hits = []
    
    for tweet in tweet_list:
        tid = tweet["id"]
        text = tweet.get("text", "")
        author_id = tweet.get("author_id", "")
        author = users.get(author_id, author_id)
        
        hits = extract_patterns(text, author, tid)
        if hits:
            all_hits.extend(hits)
            for h in hits:
                if h["type"] == "ca":
                    print(f"  🚀 CA [{h['chain']}] @{author}: {h['ca']}")
                else:
                    print(f"  📣 KEY [{h['priority']}] @{author}: {h['snippet'][:80]}...")
    
    if all_hits:
        send_telegram_alert(all_hits)
    
    # Update state
    data["last_tweet_id"] = new_highest_id
    save_seen(data)
    
    print(f"  Processed {len(tweet_list)} tweets, {len(all_hits)} alerts")


if __name__ == "__main__":
    main()
