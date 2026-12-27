import asyncio
import json
from datetime import date, datetime, timezone
from pathlib import Path
from easyenergy import EasyEnergy, ElectricityGranularity, VatOption

OUT_FILE = Path("/config/www/easyenergy.json")

async def main() -> None:
    today = date.today()
    async with EasyEnergy(vat=VatOption.INCLUDE) as client:
        energy = await client.energy_prices(
            today,
            today,
            granularity=ElectricityGranularity.HOUR,
        )

    prices_today = [
        {
            "start": item.starts_at.astimezone(timezone.utc).isoformat(),
            "value": round(float(item.invoice_price), 5),
        }
        for item in energy.intervals
    ]

    now_hour = datetime.now().astimezone().replace(minute=0, second=0, microsecond=0)
    current_interval = next(
        (
            item
            for item in energy.intervals
            if item.starts_at.astimezone().replace(minute=0, second=0, microsecond=0)
            == now_hour
        ),
        None,
    )

    current_invoice = (
        float(current_interval.invoice_price)
        if current_interval is not None
        else float(energy.current_invoice_price)
    )
    current_market = (
        float(current_interval.price_inc_vat)
        if current_interval is not None
        else float(energy.current_market_price)
    )

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "current_invoice_price": round(current_invoice, 5),
        "current_market_price": round(current_market, 5),
        "average_price": round(float(energy.average_price), 5),
        "min_price": round(float(energy.extreme_prices[0]), 5),
        "max_price": round(float(energy.extreme_prices[1]), 5),
        "lowest_time": energy.lowest_price_time.astimezone().strftime("%H:%M"),
        "highest_time": energy.highest_price_time.astimezone().strftime("%H:%M"),
        "prices_today": prices_today,
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(OUT_FILE)

if __name__ == "__main__":
    asyncio.run(main())


import json, os, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Amsterdam")
OUT = "/config/www/easyenergy.json" if os.path.isdir("/config/www") else "/homeassistant/www/easyenergy.json"

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))

def fetch_gas():
    now_utc = datetime.now(timezone.utc)
    s = (now_utc - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    e = (now_utc + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for url in (
        f"https://mijn.easyenergy.com/nl/api/tariff/getGasTariffs?start={s}&end={e}&inclVat=true",
        f"https://mijn.easyenergy.com/nl/api/tariff/getGasTariffs?start={s}&end={e}&inclVat=false",
    ):
        try:
            data = fetch_json(url)
            if isinstance(data, list) and data:
                rows = [{"start": i.get("TimestampFrom") or i.get("start"), "value": float(i.get("TariffUsage") if i.get("TariffUsage") is not None else i.get("Price"))} for i in data if (i.get("TariffUsage") is not None or i.get("Price") is not None)]
                rows.sort(key=lambda x: x["start"])
                return rows
        except Exception:
            pass
    return []

def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data = json.load(open(OUT, encoding="utf-8")) if os.path.isfile(OUT) else {}
    gas_rows = fetch_gas()
    now_iso = datetime.now(TZ).isoformat()
    cur_gas = gas_rows[-1]["value"] if gas_rows else None
    data.update({"updated_at": data.get("updated_at") or now_iso, "current_gas_invoice_price": cur_gas, "current_gas_market_price": cur_gas, "gas_prices_today": gas_rows})
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, indent=2)
    os.replace(tmp, OUT)

if __name__ == "__main__": main()