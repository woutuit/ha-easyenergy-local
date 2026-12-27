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


def main():
    update_gas_in_output()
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

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Amsterdam")
OUT = "/config/www/easyenergy.json" if os.path.isdir("/config/www") else "/homeassistant/www/easyenergy.json"

def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def _extract_rows(payload):
    rows = []
    if isinstance(payload, dict):
        for key in ("gas_prices", "gasPrices", "prices", "items", "data"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
    if not isinstance(payload, list):
        return rows
    for item in payload:
        if not isinstance(item, dict):
            continue
        start = item.get("start") or item.get("timestampFrom") or item.get("TimestampFrom") or item.get("from")
        val = None
        for k in ("price", "value", "tariffUsage", "TariffUsage", "average_price", "averagePrice", "marketPrice", "MarketPrice"):
            if isinstance(item.get(k), dict):
                val = item[k].get("total") or item[k].get("value") or item[k].get("price")
                if val is not None:
                    break
            elif item.get(k) is not None:
                val = item.get(k)
                break
        if start is not None and val is not None:
            try:
                rows.append({"start": str(start), "value": float(val)})
            except (TypeError, ValueError):
                pass
    rows.sort(key=lambda r: r["start"])
    return rows

def fetch_gas_prices():
    now_utc = datetime.now(timezone.utc)
    start_s = (now_utc - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    end_s = (now_utc + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    candidates = [
        f"https://mijn.easyenergy.com/nl/api/tariff/getGasTariffs?start={start_s}&end={end_s}&inclVat=true",
        f"https://mijn.easyenergy.com/nl/api/tariff/getGasTariffs?start={start_s}&end={end_s}&inclVat=false",
        f"https://api.easyenergy.com/v1/gas?start={start_s}&end={end_s}",
        f"https://mijn.easyenergy.com/nl/api/gas?start={start_s}&end={end_s}",
    ]
    for url in candidates:
        try:
            rows = _extract_rows(_get_json(url))
            if rows:
                return rows
        except Exception:
            continue
    return []

def update_gas_in_output():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data = {}
    if os.path.isfile(OUT):
        with open(OUT, "r", encoding="utf-8") as f:
            data = json.load(f)
    gas_rows = fetch_gas_prices()
    now_iso = datetime.now(TZ).isoformat()
    now_utc_iso = datetime.now(timezone.utc).isoformat()
    past_or_now = [r for r in gas_rows if r["start"] <= now_utc_iso]
    current_gas = (past_or_now[-1]["value"] if past_or_now else gas_rows[-1]["value"]) if gas_rows else None
    data["updated_at"] = now_iso
    data["current_gas_invoice_price"] = current_gas
    data["current_gas_market_price"] = current_gas
    data["gas_prices_today"] = gas_rows
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, OUT)