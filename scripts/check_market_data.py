#!/usr/bin/env python3
"""Validate Twelve Data daily history privately; never publish external market data."""
import json
import math
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def get_daily_history(symbol, key):
    params = urlencode({'symbol': symbol, 'interval': '1day', 'outputsize': 275})
    request = Request('https://api.twelvedata.com/time_series?' + params,
                      headers={'Authorization': 'apikey ' + key, 'User-Agent': 'private-dashboard-check/1.0'})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get('status') == 'error' or 'values' not in payload:
        raise ValueError(str(payload.get('message', 'No daily history available')))
    cutoff = date.today() - timedelta(days=365)
    values = []
    for candle in payload['values']:
        day = date.fromisoformat(candle['datetime'][:10])
        low = float(candle['low'])
        close = float(candle['close'])
        if day >= cutoff and math.isfinite(low) and math.isfinite(close) and low > 0 and close > 0:
            values.append((day, low, close))
    if len(values) < 150:
        raise ValueError('Too few valid daily bars for a reliable 52-week low')
    values.sort(key=lambda x: x[0])
    last_day, _, last_close = values[-1]
    yearly_low = min(v[1] for v in values)
    return last_day, last_close, yearly_low


def main():
    key = os.environ.get('TWELVE_DATA_API_KEY', '').strip()
    if not key:
        sys.exit('TWELVE_DATA_API_KEY secret is not configured')
    with Path('holdings.json').open(encoding='utf-8') as file:
        holdings = json.load(file)['holdings']
    symbols = sorted({str(row['ticker']).strip().upper() for row in holdings if float(row['weight']) >= 5})
    if not symbols:
        sys.exit('No qualifying tickers in holdings.json')
    print(f'Checking {len(symbols)} unique symbols. Results remain in this private workflow; no public file is changed.', flush=True)
    failed=[]
    checked=0
    for index,symbol in enumerate(symbols):
        if index:
            time.sleep(9)  # remain well within the 8-credit-per-minute Basic allowance
        try:
            when, close, low = get_daily_history(symbol, key)
            distance = 100 * (close / low - 1)
            # Do not publish prices, alert decisions, or derived indicators in public Action logs.
            assert math.isfinite(distance)
            checked+=1
            print(f'{symbol}: historical data validated', flush=True)
        except Exception as exc:
            failed.append(symbol)
            print(f'{symbol}: unable to validate ({exc.__class__.__name__}: {exc})', flush=True)
    print(f'Successful: {checked}; unavailable: {len(failed)}', flush=True)
    if failed:
        sys.exit('Some tickers could not be validated; check symbol access/plan limits: '+', '.join(failed))

if __name__ == '__main__':
    main()
