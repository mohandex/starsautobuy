from telethon import events
from utils import load_config, save_config


def register(client):
    @client.on(events.NewMessage(pattern=r"/setmax (\d+)"))
    async def setmax_handler(event):
        maxv = int(event.pattern_match.group(1))
        cfg = load_config()
        if cfg.get("filters"):
            cfg["filters"][0]["criteria"]["max_price_stars"] = maxv
            save_config(cfg)
            await event.respond(f"حداکثر قیمت ستاره روی {maxv} تنظیم شد")
        else:
            await event.respond("هیچ فیلتری تعریف نشده است")

    @client.on(events.NewMessage(pattern=r"/addmodel (\S+)"))
    async def addmodel_handler(event):
        model = event.pattern_match.group(1)
        cfg = load_config()
        if cfg.get("filters"):
            arr = cfg["filters"][0]["criteria"].get("model") or []
            if model not in arr:
                arr.append(model)
            cfg["filters"][0]["criteria"]["model"] = arr
            save_config(cfg)
            await event.respond(f"مدل {model} اضافه شد")
        else:
            await event.respond("هیچ فیلتری تعریف نشده است")

    @client.on(events.NewMessage(pattern=r"/addcolor (\S+)"))
    async def addcolor_handler(event):
        color = event.pattern_match.group(1).lower()
        cfg = load_config()
        if cfg.get("filters"):
            arr = cfg["filters"][0]["criteria"].get("color") or []
            if color not in arr:
                arr.append(color)
            cfg["filters"][0]["criteria"]["color"] = arr
            save_config(cfg)
            await event.respond(f"رنگ {color} اضافه شد")
        else:
            await event.respond("هیچ فیلتری تعریف نشده است")