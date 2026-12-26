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
