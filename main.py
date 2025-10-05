import asyncio
import os
import time
from typing import List, Dict, Any

from telethon import TelegramClient, events, functions, types
from telethon.errors import RPCError
from dotenv import load_dotenv

from utils import load_config, save_config, gift_matches_filter, infer_model_color_from_document
from commands import register as register_commands


load_dotenv()

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
SESSION_NAME = os.getenv("SESSION_NAME", "autobuy_stars.session")
CONTROL_CHAT = os.getenv("CONTROL_CHAT", "me")

client = TelegramClient(SESSION_NAME, API_ID, API_HASH)


monitor_enabled = False
last_hash = 0
cached_gifts = []
selection_state: Dict[int, Dict[str, Any]] = {}


async def fetch_gifts() -> List:
    global last_hash, cached_gifts
    try:
        res = await client(functions.payments.GetStarGiftsRequest(hash=last_hash))
        # payments.starGifts or payments.starGiftsNotModified
        if hasattr(res, "gifts"):
            last_hash = getattr(res, "hash", 0) or 0
            cached_gifts = list(res.gifts)
            return cached_gifts
        # not modified: return cached
        return cached_gifts
    except AttributeError:
        # Telethon version might not yet support StarGifts; return cache
        return cached_gifts
    except RPCError:
        return cached_gifts


@client.on(events.NewMessage(pattern=r"/list"))
async def list_handler(event):
    gifts = await fetch_gifts()
    if not gifts:
        await event.respond("هیچ گیفتی یافت نشد. ممکن است بازار خالی باشد یا نسخه تلثون از متد ستاره‌ها پشتیبانی نکند.")
        return
    models = set()
    colors = set()
    for g in gifts:
        m, c = infer_model_color_from_document(getattr(g, "sticker", None))
        if m:
            models.add(m)
        if c:
            colors.add(c)
    text = "مدل‌ها: " + (", ".join(sorted(models)) or "—") + "\n" + \
           "رنگ‌ها: " + (", ".join(sorted(colors)) or "—")
    await event.respond(text)


@client.on(events.NewMessage(pattern=r"/debuggifts"))
async def debug_gifts(event):
    gifts = await fetch_gifts()
    count = len(gifts)
    preview = []
    for g in gifts:
        preview.append(f"id={getattr(g,'id',None)} stars={getattr(g,'stars',None)} limited={getattr(g,'limited',None)}")
    msg = f"تعداد گیفت‌ها: {count}\n" + ("\n".join(preview) if preview else "—")
    # Split message if too long for Telegram limits
    if len(msg) > 4096:
        chunks = []
        lines = msg.split('\n')
        current_chunk = lines[0] + '\n'  # Start with count line
        for line in lines[1:]:
            if len(current_chunk) + len(line) + 1 > 4090:
                chunks.append(current_chunk.rstrip())
                current_chunk = line + '\n'
            else:
                current_chunk += line + '\n'
        if current_chunk.strip():
            chunks.append(current_chunk.rstrip())
        
        for i, chunk in enumerate(chunks):
            if i == 0:
                await event.respond(chunk)
            else:
                await event.respond(f"ادامه ({i+1}/{len(chunks)}):\n{chunk}")
    else:
        await event.respond(msg)


async def try_buy_gift(gift, recipient: Any, hide_name: bool = False, message: str = "") -> bool:
    try:
        invoice = types.InputInvoiceStarGift(
            hide_name=hide_name,
            peer=recipient,
            gift_id=gift.id,
            message=types.TextWithEntities(message, []) if message else None,
        )
        form = await client(functions.payments.GetPaymentFormRequest(invoice=invoice))
        # Stars flow: sendStarsForm
        result = await client(functions.payments.SendStarsFormRequest(form_id=form.form_id, invoice=invoice))
        # If verification needed, this returns payments.paymentVerificationNeeded with url, we won't handle webview here.
        # Success returns payments.paymentResult with updates we can ignore.
        return True
    except RPCError as e:
        # common failures: BALANCE_TOO_LOW, STARGIFT_USAGE_LIMITED, FORM_EXPIRED
        return False


async def monitor_loop():
    while True:
        cfg = load_config()
        interval = int(cfg.get("poll_interval_seconds", 10))
        if not monitor_enabled:
            await asyncio.sleep(1)
            continue
        gifts = await fetch_gifts()
        if gifts:
            for flt in cfg.get("filters", []):
                if not flt.get("enabled", True):
                    continue
                criteria = flt.get("criteria", {})
                for g in gifts:
                    if gift_matches_filter(g, criteria):
                        # determine recipient
                        rcpt = (flt.get("buy", {}) or {}).get("recipient", "self")
                        if rcpt in ("self", "me"):
                            recipient = types.InputPeerSelf()
                        else:
                            try:
                                recipient = await client.get_input_entity(rcpt)
                            except Exception:
                                recipient = types.InputPeerSelf()
                        ok = await try_buy_gift(
                            g,
                            recipient,
                            hide_name=bool(flt.get("buy", {}).get("hide_name", False)),
                            message=flt.get("buy", {}).get("message", ""),
                        )
                        if ok:
                            await client.send_message(CONTROL_CHAT, f"خرید موفق: gift_id={g.id} قیمت={g.stars}")
                        else:
                            await client.send_message(CONTROL_CHAT, f"خرید ناموفق: gift_id={g.id} قیمت={g.stars}")
        await asyncio.sleep(max(1, interval))


@client.on(events.NewMessage(pattern=r"/start"))
async def start_handler(event):
    menu = (
        "پنل کنترل:\n"
        "1) شروع مانیتور\n"
        "2) توقف مانیتور\n"
        "3) نمایش فیلترها\n"
        "4) انتخاب مدل‌ها\n"
        "5) انتخاب رنگ‌ها\n"
        "6) تنظیم سقف قیمت (عدد را ارسال کنید)\n"
        "7) پاک‌سازی فیلترها\n"
        "8) تنظیم حداقل قیمت (عدد را ارسال کنید)\n"
        "9) تنظیم گیرنده هدیه (username یا ID)\n"
        "10) حالت خرید فقط limited (on/off)\n"
        "— یک شماره ارسال کنید."
    )
    selection_state[event.chat_id] = {"mode": "menu"}
    await event.respond(menu)


@client.on(events.NewMessage)
async def numeric_handler(event):
    # Respond only to plain numbers when a selection state exists
    state = selection_state.get(event.chat_id)
    text = (event.raw_text or "").strip()
    if not state:
        return
    mode = state.get("mode")
    if mode == "menu":
        if text == "1":
            global monitor_enabled
            monitor_enabled = True
            await event.respond("مانیتور روشن شد")
        elif text == "2":
            monitor_enabled = False
            await event.respond("مانیتور خاموش شد")
        elif text == "3":
            cfg = load_config()
            txt = "فیلترها:\n"
            for i, f in enumerate(cfg.get("filters", [])):
                crit = f.get('criteria', {})
                buy = f.get('buy', {})
                txt += (
                    f"[{i}] {f.get('name')} | enabled={f.get('enabled')} | "
                    f"min={crit.get('min_price_stars')} | max={crit.get('max_price_stars')} | "
                    f"limited_only={crit.get('limited_only')} | "
                    f"recipient={buy.get('recipient', 'self')}\n"
                )
            await event.respond(txt)
        elif text == "4":
            gifts = await fetch_gifts()
            models = sorted({infer_model_color_from_document(getattr(g, "sticker", None))[0] for g in gifts if infer_model_color_from_document(getattr(g, "sticker", None))[0]})
            if not models:
                await event.respond("مدلی یافت نشد")
            else:
                opts = "\n".join(f"{i+1}) {m}" for i, m in enumerate(models))
                await event.respond("مدل موردنظر را انتخاب کنید:\n" + opts)
                selection_state[event.chat_id] = {"mode": "pick_models", "options": models}
        elif text == "5":
            gifts = await fetch_gifts()
            colors = sorted({infer_model_color_from_document(getattr(g, "sticker", None))[1] for g in gifts if infer_model_color_from_document(getattr(g, "sticker", None))[1]})
            if not colors:
                await event.respond("رنگی یافت نشد")
            else:
                opts = "\n".join(f"{i+1}) {c}" for i, c in enumerate(colors))
                await event.respond("رنگ موردنظر را انتخاب کنید:\n" + opts)
                selection_state[event.chat_id] = {"mode": "pick_colors", "options": colors}
        elif text == "6":
            await event.respond("یک عدد برای سقف قیمت (⭐) ارسال کنید:")
            selection_state[event.chat_id] = {"mode": "set_price"}
        elif text == "7":
            cfg = load_config()
            if cfg.get("filters"):
                cfg["filters"][0]["criteria"]["model"] = []
                cfg["filters"][0]["criteria"]["color"] = []
                cfg["filters"][0]["criteria"]["max_price_stars"] = None
                cfg["filters"][0]["criteria"]["min_price_stars"] = None
                cfg["filters"][0]["criteria"]["limited_only"] = False
                save_config(cfg)
            await event.respond("فیلترها پاک شدند")
        elif text == "8":
            await event.respond("یک عدد برای حداقل قیمت (⭐) ارسال کنید:")
            selection_state[event.chat_id] = {"mode": "set_min_price"}
        elif text == "9":
            await event.respond("گیرنده هدیه را ارسال کنید (self/me یا @username/ID):")
            selection_state[event.chat_id] = {"mode": "set_recipient"}
        elif text == "10":
            await event.respond("حالت فقط limited را ارسال کنید: on یا off")
            selection_state[event.chat_id] = {"mode": "set_limited"}
        else:
            await event.respond("گزینه نامعتبر. لطفاً یک شماره از منو ارسال کنید.")
    elif mode == "pick_models":
        if text.isdigit():
            idx = int(text) - 1
            options = state.get("options", [])
            if 0 <= idx < len(options):
                model = options[idx]
                cfg = load_config()
                arr = cfg["filters"][0]["criteria"].get("model") or []
                if model not in arr:
                    arr.append(model)
                cfg["filters"][0]["criteria"]["model"] = arr
                save_config(cfg)
                await event.respond(f"مدل {model} افزوده شد")
                selection_state[event.chat_id] = {"mode": "menu"}
            else:
                await event.respond("شماره نامعتبر است.")
        else:
            await event.respond("لطفاً شماره مدل را ارسال کنید.")
    elif mode == "pick_colors":
        if text.isdigit():
            idx = int(text) - 1
            options = state.get("options", [])
            if 0 <= idx < len(options):
                color = (options[idx] or "").lower()
                cfg = load_config()
                arr = cfg["filters"][0]["criteria"].get("color") or []
                if color not in arr:
                    arr.append(color)
                cfg["filters"][0]["criteria"]["color"] = arr
                save_config(cfg)
                await event.respond(f"رنگ {color} افزوده شد")
                selection_state[event.chat_id] = {"mode": "menu"}
            else:
                await event.respond("شماره نامعتبر است.")
        else:
            await event.respond("لطفاً شماره رنگ را ارسال کنید.")
    elif mode == "set_price":
        try:
            val = int(text)
        except Exception:
            await event.respond("لطفاً یک عدد معتبر ارسال کنید.")
            return
        cfg = load_config()
        cfg["filters"][0]["criteria"]["max_price_stars"] = val
        save_config(cfg)
        await event.respond(f"حداکثر قیمت روی {val} ⭐ تنظیم شد")
        selection_state[event.chat_id] = {"mode": "menu"}
    elif mode == "set_min_price":
        try:
            val = int(text)
        except Exception:
            await event.respond("لطفاً یک عدد معتبر ارسال کنید.")
            return
        cfg = load_config()
        cfg["filters"][0]["criteria"]["min_price_stars"] = val
        save_config(cfg)
        await event.respond(f"حداقل قیمت روی {val} ⭐ تنظیم شد")
        selection_state[event.chat_id] = {"mode": "menu"}
    elif mode == "set_recipient":
        rcpt = text.strip()
        if rcpt.lower() in ("self", "me"):
            rcpt = "self"
        cfg = load_config()
        if not cfg.get("filters"):
            await event.respond("فیلترها پیکربندی نشده‌اند.")
            selection_state[event.chat_id] = {"mode": "menu"}
            return
        if not cfg["filters"][0].get("buy"):
            cfg["filters"][0]["buy"] = {}
        cfg["filters"][0]["buy"]["recipient"] = rcpt
        save_config(cfg)
        await event.respond(f"گیرنده هدیه روی {rcpt} تنظیم شد")
        selection_state[event.chat_id] = {"mode": "menu"}
    elif mode == "set_limited":
        val = (text or "").strip().lower()
        if val not in ("on", "off"):
            await event.respond("لطفاً یکی از مقادیر on یا off را ارسال کنید.")
            return
        cfg = load_config()
        cfg["filters"][0]["criteria"]["limited_only"] = (val == "on")
        save_config(cfg)
        await event.respond(f"حالت فقط limited {'فعال' if val=='on' else 'غیرفعال'} شد")
        selection_state[event.chat_id] = {"mode": "menu"}

@client.on(events.NewMessage(pattern=r"/limited (on|off)"))
async def limited_cmd(event):
    val = event.pattern_match.group(1)
    cfg = load_config()
    cfg["filters"][0]["criteria"]["limited_only"] = (val == "on")
    save_config(cfg)
    await event.respond(f"حالت فقط limited {'فعال' if val=='on' else 'غیرفعال'} شد")


@client.on(events.NewMessage(pattern=r"/interval (\d+)"))
async def interval_handler(event):
    try:
        secs = int(event.pattern_match.group(1))
        cfg = load_config()
        cfg["poll_interval_seconds"] = max(1, secs)
        save_config(cfg)
        await event.respond(f"بازه مانیتور به {secs} ثانیه تغییر کرد.")
    except Exception:
        await event.respond("فرمت دستور اشتباه است.")


@client.on(events.NewMessage(pattern=r"/monitor (on|off)"))
async def monitor_cmd(event):
    global monitor_enabled
    val = event.pattern_match.group(1)
    monitor_enabled = val == "on"
    await event.respond(f"مانیتور {'روشن' if monitor_enabled else 'خاموش'} شد.")


async def main():
    await client.start()
    # register command handlers
    register_commands(client)
    asyncio.create_task(monitor_loop())
    print("User-bot started. Use /start in CONTROL_CHAT.")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())