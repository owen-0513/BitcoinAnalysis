import os
import tempfile
from datetime import datetime, timezone

import pandas as pd
import requests


def coingecko(path, params):
    key = os.getenv('COINGECKO_DEMO_API_KEY')
    headers = {'x-cg-demo-api-key': key} if key else {}
    response = requests.get('https://api.coingecko.com/api/v3/' + path,
                            params=params, headers=headers, timeout=(2, 4))
    response.raise_for_status()
    return response.json()


def save_csv(df, filename):
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(filename) or '.', delete=False) as tmp:
        path = tmp.name
    try:
        df.to_csv(path, index=False)
        os.replace(path, filename)
    finally:
        if os.path.exists(path):
            os.unlink(path)


def calculate_time_range(filename, days=90):
    # Never request the entire gap since a bundled snapshot.
    end = int(datetime.now(timezone.utc).timestamp())
    return end - min(90, max(1, int(days))) * 86400, end


def update_historical_data(coin, filename, days=90):
    start, end = calculate_time_range(filename, days)
    try:
        data = coingecko(f'coins/{coin}/market_chart/range',
                         {'vs_currency': 'usd', 'from': start, 'to': end})
        frame = pd.DataFrame(data['prices'], columns=['timestamp', 'price'])
        frame['timestamp'] = pd.to_datetime(frame['timestamp'], unit='ms', utc=True).dt.tz_localize(None)
        frame['price'] = pd.to_numeric(frame['price'], errors='coerce')
        frame = frame.dropna().sort_values('timestamp').drop_duplicates('timestamp', keep='last')
        frame = frame[(frame.price > 0) & (frame.price < float('inf'))]
        if len(frame) < 20:
            raise ValueError('Insufficient valid observations')
        if os.path.exists(filename):
            old = pd.read_csv(filename)
            old['timestamp'] = pd.to_datetime(old['timestamp'], utc=True, errors='coerce', format='mixed').dt.tz_localize(None)
            if old.timestamp.max() > frame.timestamp.max():
                raise ValueError('Older than cache')
            frame = pd.concat([old[old.timestamp < frame.timestamp.min()], frame], ignore_index=True)
        save_csv(frame, filename)
        return True
    except (requests.RequestException, ValueError, KeyError, TypeError, OSError) as exc:
        print('History refresh failed:', coin, type(exc).__name__, getattr(getattr(exc, 'response', None), 'status_code', None))
        return False


def fetch_historical_data(coin, filename, days='90'):
    return update_historical_data(coin, filename, days)


if __name__ == '__main__':
    for name in ('bitcoin', 'ethereum'):
        update_historical_data(name, name + '_historical_prices.csv')
