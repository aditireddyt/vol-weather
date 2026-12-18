import os
import pandas as pd
import yfinance as yf
import numpy as np

# download prices
spy_data = yf.download('SPY', period='max', auto_adjust=True, progress=False)
svxy_data = yf.download('SVXY', period='max', auto_adjust=True, progress=False)
vixy_data = yf.download('VIXY', period='max', auto_adjust=True, progress=False)

                        
# keep only the close price
market_price_data = pd.DataFrame()
market_price_data['spy'] = spy_data['Close']
market_price_data['svxy'] = svxy_data['Close']
market_price_data['vixy'] = vixy_data['Close']

# daily returns and realized vol
market_returns = market_price_data.pct_change(fill_method=None)

def realized_vol(ret, window):
    return np.sqrt((ret ** 2).rolling(window).mean() * 252) * 100

real_vol_1d  = realized_vol(market_returns, 1)
real_vol_5d  = realized_vol(market_returns, 5)
real_vol_22d = realized_vol(market_returns, 22)

# forecast targets (SPY)
# next month's realized vol: today's row gets the 22-day vol from 22 days ahead
spy_rv_next = real_vol_22d['spy'].shift(-22)

# spike flag: next month's vol is much higher than today's
spy_ratio = spy_rv_next / real_vol_22d['spy']
spy_spike = ((spy_ratio >= 1.5) & (spy_rv_next >= 20)).astype(float)
spy_spike = spy_spike.where(spy_ratio.notna())   # unknown stays NaN, never 0

# putting everything in one table and saving
spy_side = pd.DataFrame()
spy_side['spy_price'] = market_price_data['spy']
spy_side['svxy_price'] = market_price_data['svxy']
spy_side['vixy_price'] = market_price_data['vixy']

spy_side['spy_ret'] = market_returns['spy']
spy_side['svxy_ret'] = market_returns['svxy']
spy_side['vixy_ret'] = market_returns['vixy']

spy_side['spy_rv1'] = real_vol_1d['spy']
spy_side['spy_rv5'] = real_vol_5d['spy']
spy_side['spy_rv22'] = real_vol_22d['spy']
spy_side['svxy_rv1'] = real_vol_1d['svxy']
spy_side['svxy_rv5'] = real_vol_5d['svxy']
spy_side['svxy_rv22'] = real_vol_22d['svxy']
spy_side['vixy_rv1'] = real_vol_1d['vixy']
spy_side['vixy_rv5'] = real_vol_5d['vixy']
spy_side['vixy_rv22'] = real_vol_22d['vixy']

spy_side['spy_rv_next'] = spy_rv_next
spy_side['spy_rv_spike'] = spy_spike

# checks
assert spy_side.index.is_unique and spy_side.index.is_monotonic_increasing
assert spy_side['spy_rv_next'].tail(22).isna().all()
assert spy_side['spy_rv22'].head(22 - 1).isna().all()
assert (spy_side['spy_rv22'].dropna() >= 0).all()

print('Rows:', len(spy_side), '| from', spy_side.index[0].date(), 'to', spy_side.index[-1].date())
print('Spike share of days:', round(spy_side['spy_rv_spike'].mean(), 3))
print('SPY 22d vol, Mar-Apr 2020 max:', round(spy_side.loc['2020-03':'2020-04', 'spy_rv22'].max(), 1))
print('Missing values per column:')
print(spy_side.isna().sum())

spy_side.index.name = 'date'
os.makedirs('data', exist_ok=True)
spy_side.to_parquet('data/spy_side.parquet')
print('Saved data/spy_side.parquet')
