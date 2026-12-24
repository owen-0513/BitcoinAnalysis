import pandas as pd
from get_historical_data import save_csv
from get_historical_data import update_historical_data

def calculate_rsi(series, window):
    """計算相對強弱指標 (RSI)"""
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calculate_macd(series, short_window=12, long_window=26, signal_window=9):
    """計算移動平均收斂擴散指標 (MACD)"""
    ema_short = series.ewm(span=short_window, adjust=False).mean()
    ema_long = series.ewm(span=long_window, adjust=False).mean()
    macd = ema_short - ema_long
    signal = macd.ewm(span=signal_window, adjust=False).mean()
    return macd, signal, macd - signal

def calculate_smc_support_resistance(df, window=14):
    """計算支撐與阻力位"""
    df['rolling_max'] = df['price'].rolling(window=window).max()
    df['rolling_min'] = df['price'].rolling(window=window).min()
    return df['rolling_max'], df['rolling_min']

def calculate_features(df, asset_name):
    """計算指定資產的所有技術指標"""
    if 'price' not in df.columns:
        raise ValueError(f"'{asset_name}' 資料中缺少 'price' 列")
    
    df.dropna(subset=['price'], inplace=True)

    # 計算技術指標
    df["price_change"] = df["price"].pct_change()
    df["rolling_mean_5"] = df["price"].rolling(window=5).mean()
    df["rolling_mean_10"] = df["price"].rolling(window=10).mean()
    df["rsi"] = calculate_rsi(df["price"], window=14)
    df["price_lag_1"] = df["price"].shift(1)
    df["price_lag_2"] = df["price"].shift(2)
    
    # 計算 MACD
    df["macd"], df["signal_line"], _ = calculate_macd(df["price"])
    
    # 計算 SMC 支撐與阻力
    df["smc_resistance"], df["smc_support"] = calculate_smc_support_resistance(df, window=14)

    df["current_price"] = df["price"]
    
    # 填充 NaN 值
    df.fillna(0, inplace=True)

    # 保存結果
    output_filename = f"{asset_name.lower()}_features.csv"
    save_csv(df, output_filename)
    print(f"{asset_name} 的特徵數據已保存到 {output_filename}")


def update_feature_files():
    updated = {}
    for coin, symbol in [('bitcoin', 'btc'), ('ethereum', 'eth')]:
        filename = coin + '_historical_prices.csv'
        updated[symbol] = update_historical_data(coin, filename)
        if updated[symbol]:
            calculate_features(pd.read_csv(filename), symbol.upper())
    return updated


def main():
    """主函數：更新並計算特徵"""
    update_feature_files()

if __name__ == "__main__":
    main()
