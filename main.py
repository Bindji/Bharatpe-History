
import os
import logging
import asyncio
import requests
import pytz

from datetime import datetime, timedelta
from aiohttp import web

logging.basicConfig(level=logging.INFO)

async def bharatpe_history(request):
    try:
        token = request.query.get("token")
        merchant_id = request.query.get("merchant")

        if not token or not merchant_id:
            return web.json_response({
                "status": "FAIL",
                "message": "Missing token or merchant"
            }, status=400)

        india_tz = pytz.timezone("Asia/Kolkata")
        now = datetime.now(india_tz)
        last_24_hours = now - timedelta(hours=24)

        from_date = last_24_hours.strftime("%Y-%m-%d")
        to_date = now.strftime("%Y-%m-%d")

        url = (
            "https://payments-tesseract.bharatpe.in/api/v1/merchant/transactions"
            f"?module=PAYMENT_QR&merchantId={merchant_id}"
            f"&sDate={from_date}&eDate={to_date}"
        )

        headers = {
            "token": token,
            "user-agent": "Mozilla/5.0"
        }

        def fetch_data():
            response = requests.get(
                url,
                headers=headers,
                timeout=20
            )
            response.raise_for_status()
            return response.json()

        data = await asyncio.to_thread(fetch_data)

        raw_transactions = data.get("data", {}).get("transactions", [])

        transactions = []
        total_amount = 0

        for txn in raw_transactions:
            ts = txn.get("paymentTimestamp")

            if ts:
                payment_date = datetime.fromtimestamp(
                    ts / 1000,
                    tz=india_tz
                )

                if payment_date < last_24_hours:
                    continue

                date = payment_date.strftime("%d-%m-%Y %H:%M:%S")
            else:
                date = "NA"

            amount = txn.get("amount", 0)

            try:
                total_amount += float(amount or 0)
            except (ValueError, TypeError):
                pass

            transactions.append({
                "name": txn.get("payerName", "अज्ञात"),
                "amount": amount,
                "transaction_id": txn.get("transactionId", "NA"),
                "utr": txn.get("bankReferenceNo", "NA"),
                "bank_reference_no": txn.get("bankReferenceNo", "NA"),
                "payment_method": (
                    txn.get("payerHandle")
                    or txn.get("sourceChannel")
                    or txn.get("channel")
                    or "NA"
                ),
                "status": txn.get("status", "NA"),
                "date": date,
                "payment_timestamp": ts
            })

        transactions.sort(
            key=lambda x: x.get("payment_timestamp") or 0,
            reverse=True
        )

        return web.json_response({
            "status": "SUCCESS",
            "total_transactions": len(transactions),
            "total_amount": round(total_amount, 2),
            "from": from_date,
            "to": to_date,
            "transactions": transactions
        })

    except requests.RequestException:
        logging.exception("BharatPe API request failed")
        return web.json_response({
            "status": "FAIL",
            "message": "BharatPe API request failed"
        }, status=502)

    except Exception:
        logging.exception("BharatPe history error")
        return web.json_response({
            "status": "FAIL",
            "message": "Internal server error"
        }, status=500)


async def home(request):
    return web.json_response({
        "status": "SUCCESS",
        "message": "BharatPe History API is Running"
    })


app = web.Application()
app.router.add_get("/", home)
app.router.add_get("/ping", home)
app.router.add_get("/bharatpe_history", bharatpe_history)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    web.run_app(app, host="0.0.0.0", port=port)
