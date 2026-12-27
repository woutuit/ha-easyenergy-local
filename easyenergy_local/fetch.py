import asyncio
import json
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from easyenergy import EasyEnergy, ElectricityGranularity, VatOption

OUT_FILE = Path("/config/www/easyenergy.json")
LOCAL_TZ = ZoneInfo("Europe/Amsterdam")

def _resolve_gas_hour(gas_rows: list[dict], now_utc: datetime) -> str:
    if gas_rows:
        past = [r for r in gas_rows if r.get("start") and r["start"] <= now_utc.isoformat()]
        chosen = past[-1] if past else gas_rows[-1]
        try:
            dt = datetime.fromisoformat(chosen["start"]).astimezone(LOCAL_TZ)
            return dt.strftime("%H:00")
        except Exception:
            pass
    return now_utc.astimezone(LOCAL_TZ).strftime("%H:00")

async def _fetch_gas_payload(client: EasyEnergy, today: date, now_utc: datetime) -> tuple[float | None, float | None, list[dict]]:
    gas_fn = getattr(client, "gas_prices", None)
    if not callable(gas_fn):
        return None, None, []
    try:
        gas = await gas_fn(today, today)
    except Exception:
        return None, None, []

    intervals = getattr(gas, "intervals", None) or []
    rows = []
    for item in intervals:
        starts_at = getattr(item, "starts_at", None)
        val = getattr(item, "invoice_price", None)
        if val is None:
            val = getattr(item, "price_inc_vat", None)
        if val is None:
            val = getattr(item, "average_price", None)
        if starts_at is not None and val is not None:
            rows.append({
                "start": starts_at.astimezone(timezone.utc).isoformat(),
                "value": round(float(val), 5),
            })

    current = getattr(gas, "current_invoice_price", None)
    if current is None and rows:
        past = [r for r in rows if r["start"] <= now_utc.isoformat()]
        current = (past[-1] if past else rows[-1])["value"]
    market = getattr(gas, "current_market_price", None)
    if market is None:
        market = current
    return (
        round(float(current), 5) if current is not None else None,
        round(float(market), 5) if market is not None else None,
        rows,
    )

async def main() -> None:
    today = date.today()
    now_utc = datetime.now(timezone.utc)
    async with EasyEnergy(vat=VatOption.INCLUDE) as client:
        energy = await client.energy_prices(
            today,
            today,
            granularity=ElectricityGranularity.HOUR,
        )
        gas_inv, gas_mkt, gas_rows = await _fetch_gas_payload(client, today, now_utc)

    prices_today = [
        {
            "start": item.starts_at.astimezone(timezone.utc).isoformat(),
            "value": round(float(item.invoice_price), 5),
        }
        for item in energy.intervals
    ]

    now_hour = datetime.now(LOCAL_TZ).replace(minute=0, second=0, microsecond=0)
    current_interval = next(
        (
            item
            for item in energy.intervals
            if item.starts_at.astimezone(LOCAL_TZ).replace(minute=0, second=0, microsecond=0)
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

    existing = {}
    if OUT_FILE.is_file():
        try:
            existing = json.loads(OUT_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    if not gas_rows and existing.get("gas_prices_today"):
        gas_rows = existing["gas_prices_today"]
        gas_inv = existing.get("current_gas_invoice_price")
        gas_mkt = existing.get("current_gas_market_price")

    gas_price_hour = _resolve_gas_hour(gas_rows, now_utc)

    payload = {
        "updated_at": now_utc.isoformat(),
        "current_invoice_price": round(current_invoice, 5),
        "current_market_price": round(current_market, 5),
        "average_price": round(float(energy.average_price), 5),
        "min_price": round(float(energy.extreme_prices[0]), 5),
        "max_price": round(float(energy.extreme_prices[1]), 5),
        "lowest_time": energy.lowest_price_time.astimezone(LOCAL_TZ).strftime("%H:%M"),
        "highest_time": energy.highest_price_time.astimezone(LOCAL_TZ).strftime("%H:%M"),
        "prices_today": prices_today,
        "current_gas_invoice_price": gas_inv,
        "current_gas_market_price": gas_mkt,
        "gas_price_hour": gas_price_hour,
        "gas_prices_today": gas_rows,
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(OUT_FILE)

if __name__ == "__main__":
    asyncio.run(main())
