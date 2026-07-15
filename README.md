# KOL Alpha Tracker 🔥

Monitor Tier S+A crypto KOLs via X API. Detect CA + keywords, alert Telegram.  
Built for VPS Singapore latency edge.

## Features

- **12 KOLs** tracked via X List (Tier S: market movers, Tier A: degen whisperers)
- **Multi-chain**: Solana (base58), ETH / Base / BSC (0x hex)
- **Keyword triggers**: HIGH prio (buy, ape, pump), MED prio (gem, sleeper, early)
- **False positive filter**: skips WSOL, USDC, USDT, mSOL, jitoSOL, PYUSD
- **60-second polling** from VPS SG (~30ms to X CDN Asia)
- **Telegram alerts** via cron job

## Architecture

```
VPS SG ──► xurl poll KOL list ──► regex match CA + keywords ──► Telegram alert
                │                         │
                ▼                         ▼
          every 60s                 deduplication
```

## Setup

### 1. Prerequisites
```bash
# xurl CLI (OAuth1.0a)
curl -fsSL https://raw.githubusercontent.com/xdevplatform/xurl/main/install.sh | bash
xurl auth oauth2 --app YOUR_APP  # one-time setup

# Python 3
python3 -m pip install --upgrade pip
```

### 2. Create KOL List
```bash
xurl -X POST /2/lists -d '{"name":"KOL Alpha Track","description":"Tier S+A degen whisperers","private":false}'
# Add members:
xurl -X POST "/2/lists/{id}/members" -d '{"user_id":"44196397"}' # @elonmusk
# ... repeat for all KOLs
```

### 3. Run Tracker
```bash
python3 kol_tracker.py
```

### 4. Cron Job (every 60s)
```
*/1 * * * * cd /path/to/kol-tracker && python3 kol_tracker.py
```

## KOLs Tracked

| Tier | Handle | Notes |
|------|--------|-------|
| S | @elonmusk | BTC/DOGE |
| S | @cz_binance | BNB ecosystem |
| S | @blknoiz06 | Solana memecoin |
| S | @0xtakoyaki | DeFi alpha |
| A | @wassiecapital | Solana degen |
| A | @dingalingts | NFT whales |
| A | @0xSisyphus | On-chain alpha |
| A | @mxzain1 | Solana bundler |
| A | @theredwillxx | Memecoin |
| A | @cryptolyxe | Sleeper finds |
| A | @rektfencer | Farm opps |
| A | @blocmates | General alpha |

## Patterns Detected

### Contract Addresses
| Chain | Pattern |
|-------|---------|
| Solana | `[1-9A-HJ-NP-Za-km-z]{32,44}` base58 |
| ETH/Base/BSC | `0x[a-fA-F0-9]{40}` hex |

### Keywords
| Priority | Triggers |
|----------|----------|
| 🔴 HIGH | buy, ape, moon, pump, send now, accumulate, position, entry |
| 🟡 MED | gem, sleeper, early, mcap <Xk, dev based, fair launch, insider |

## License

MIT — DYOR, not financial advice.
