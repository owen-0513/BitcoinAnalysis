from flask import Flask, jsonify
import requests
import pandas as pd
import joblib
from flask_cors import CORS
from threading import Lock
from time import monotonic
from get_historical_data import coingecko, save_csv
import os
from datetime import datetime, timedelta

from feature_engineering import update_feature_files

app = Flask(__name__)
CORS(app)

# 載入預訓練模型
model = joblib.load(os.getenv("BITCOIN_MODEL_PATH", "bitcoin_price_model.pkl"))
eth_model = joblib.load(os.getenv("ETHEREUM_MODEL_PATH", "ethereum_price_model.pkl"))

# Gunicorn imports the module, so refresh on demand rather than in __main__.
_locks = {kind: Lock() for kind in ('market', 'history')}
_deadlines = {}
_status = {}


def refresh(kind, action):
    with _locks[kind]:
        if monotonic() >= _deadlines.get(kind, 0):
            try:
                _status[kind] = action()
            except Exception as exc:
                app.logger.warning('%s refresh failed: %s (%s)', kind, type(exc).__name__,
                                   getattr(getattr(exc, 'response', None), 'status_code', None))
                _status[kind] = {}
            _deadlines[kind] = monotonic() + (300 if all(_status[kind].values()) and _status[kind] else 60)
        return _status[kind]


def fetch_and_update_data():
    rows = coingecko('coins/markets', {'vs_currency': 'usd', 'ids': 'bitcoin,ethereum'})
    frame = pd.DataFrame(rows)
    if len(frame) != 2 or set(frame.id) != {'bitcoin', 'ethereum'}:
        raise ValueError('Incomplete market response')
    frame['current_price'] = pd.to_numeric(frame['current_price'])
    if not frame.current_price.between(0, float('inf'), inclusive='neither').all():
        raise ValueError('Invalid market response')
    frame = frame[['id','name','current_price','market_cap','total_volume','last_updated']]
    save_csv(frame, 'cryptocurrency_prices.csv')
    return {'market': True}


def as_utc(value):
    stamp = pd.to_datetime(value, utc=True, errors='coerce')
    return None if pd.isna(stamp) else stamp.isoformat()


@app.route('/cryptocurrency')
def get_cryptocurrency_data():
    updated = refresh('market', fetch_and_update_data).get('market', False)
    try:
        df = pd.read_csv('cryptocurrency_prices.csv')
        rows = df.reindex(columns=['id','name','current_price','market_cap','total_volume','last_updated'])
        result = rows.astype(object).where(rows.notna(), None).to_dict(orient='records')
        for row in result:
            row['as_of'] = as_utc(row.pop('last_updated'))
            row['cached'] = not updated or not row['as_of']
        return jsonify(result)
    except Exception:
        return jsonify(error='Market data unavailable'), 503


def calculate_recommendations(last_price, rsi, macd, signal_line, smc_support, smc_resistance):
    """根據技術指標生成交易建議"""
    buy_price = last_price * 0.98 
    take_profit_price = buy_price * 1.1  
    stop_loss_price = buy_price * 0.95  

    # 使用 RSI 判斷做多或做空
    if rsi < 30:
        position = "做多 (RSI 指標：超賣)"
    elif rsi > 70:
        position = "做空 (RSI 指標：超買)"
    # 使用 MACD 判斷
    elif macd > signal_line:
        position = "做多 (MACD 黃金交叉)"
    elif macd < signal_line:
        position = "做空 (MACD 死亡交叉)"
    # 使用 SMC 判斷
    elif last_price <= smc_support:
        position = "做多 (接近支撐位)"
    elif last_price >= smc_resistance:
        position = "做空 (接近阻力位)"
    else:
        position = "保持觀望"

    return {
        "建議買入價格": buy_price,
        "止盈價格": take_profit_price,
        "止損價格": stop_loss_price,
        "交易建議": position
    }

def predict_price(asset):
    """通用的預測函數，用於比特幣和以太幣的價格預測"""
    try:
        df = pd.read_csv(f"{asset}_features.csv")

        # 確保沒有空值
        df.fillna(0, inplace=True)

        last_price = df["price"].iloc[-1]
        features = {
            "price_lag_1": last_price,
            "price_lag_2": df["price"].iloc[-2],
            "rolling_mean_5": df["rolling_mean_5"].iloc[-1],
            "rolling_mean_10": df["rolling_mean_10"].iloc[-1],
            "rsi": df["rsi"].iloc[-1],
            "macd": df["macd"].iloc[-1],
            "signal_line": df["signal_line"].iloc[-1],
            "smc_support": df["smc_support"].iloc[-1],
            "smc_resistance": df["smc_resistance"].iloc[-1],
        }
        features_df = pd.DataFrame([features])
        
        # 根據資產名稱選擇模型
        prediction = (model if asset == "btc" else eth_model).predict(features_df)

        recommendations = calculate_recommendations(
            last_price,
            features["rsi"],
            features["macd"],
            features["signal_line"],
            features["smc_support"],
            features["smc_resistance"]
        )

        return {
            "predicted_price": float(prediction[0]),
            "current_price": float(last_price),
            "as_of": as_utc(df['timestamp'].iloc[-1]) if 'timestamp' in df else None,
            "recommendations": recommendations
        }
    except KeyError as e:
        print(f"KeyError - 缺少的欄位: {e}")
        return {"error": f"缺少的欄位: {e}"}
    except Exception as e:
        print(f"其他錯誤: {e}")
        return {"error": str(e)}

def prediction_response(asset):
    updated = refresh('history', update_feature_files).get(asset, False)
    result = predict_price(asset)
    if 'error' in result:
        return jsonify(error='Model data unavailable'), 503
    result['cached'] = not updated or not result.get('as_of')
    return jsonify(result)


@app.route('/predict')
def predict():
    return prediction_response('btc')


@app.route('/predict_eth')
def predict_eth():
    return prediction_response('eth')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
