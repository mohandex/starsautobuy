# Auto Buy Telegram Gifts with Stars (Telethon User-Bot)

This project is a Telethon-based user-bot that monitors Telegram's Stars Gifts marketplace and auto-buys gifts that match your filters (model/color/price). It supports chat UI with inline buttons to configure filters and polling intervals.

## Features
- Fetch available gifts via MTProto (`payments.getStarGifts`).
- Categorize gifts by inferred model and color from gift sticker metadata.
- Define filters with max price, model, color, limited-only, exclude sold-out.
- Auto-buy flow using `payments.getPaymentForm` + `payments.sendStarsForm` with `inputInvoiceStarGift`.
- Chat commands and inline buttons to manage filters and start/stop monitoring.

## Setup
1. Install Python 3.10+.
2. `pip install -r requirements.txt`
3. Create `.env` based on `.env.example` with your `API_ID`, `API_HASH`, and `SESSION_NAME`.
4. Edit `config.json` to set filters and polling interval.

## Run
```
python main.py
```

## Commands
- `/start` – show control panel.
- `/filters` – list and edit filters.
- `/interval <seconds>` – set polling interval.
- `/monitor on|off` – start/stop marketplace monitoring.
- Inline buttons allow quick toggles and setting max price threshold.

## Notes
- Gifts metadata like model/color is inferred from `Document` (sticker) attributes: filename, emoji, sticker set title, or document name. Official API does not provide explicit model/color fields – this project uses heuristics you can customize.
- Buying gifts requires enough Stars balance. Transactions may fail due to `BALANCE_TOO_LOW`, `STARGIFT_USAGE_LIMITED`, or expired forms; the bot will re-fetch and retry once.