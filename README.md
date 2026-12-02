# 美股研究台

個人用的美股分析網站：市場總覽、華爾街分析師觀點（含券商準確度排名）、知名投資人 13F 持股、
12 個投資策略的十年回測。線上版：https://xpick-ed.github.io/stock_analysis/
純靜態網站，資料由 Python 管線產生。

## 使用

```bash
./update.sh     # 抓最新股價與分析師資料、重跑回測，寫入 site/data/*.json（約 1 分鐘）
./serve.sh      # http://localhost:8000
```

需要 [uv](https://docs.astral.sh/uv/)。資料來源是 Yahoo Finance（透過 yfinance），不需要 API key。

## 自動更新

`.github/workflows/update.yml` 在每個交易日美股開盤前（13:00 UTC）與收盤後（22:30 UTC）各跑一次，
重新抓資料並部署到 GitHub Pages；也可以在 Actions 頁面手動觸發。排程產生的資料不會 commit 回 repo，
repo 裡的 `site/data/` 是上次在本機執行 `./update.sh` 的結果。

## 結構

| 路徑 | 內容 |
|---|---|
| `pipeline/config.py` | 股票池、ETF、回測年數、交易成本 |
| `pipeline/fetch.py` | 下載股價與分析師資料到 `data/cache/`（不進 git）|
| `pipeline/analysts.py` | 評等正規化、券商準確度評分、各股目前觀點 |
| `pipeline/backtest.py` | 策略定義、逐日模擬器、績效指標 |
| `pipeline/gurus.py` | 知名投資人的 SEC 13F 持股（名單在 `MANAGERS`）|
| `pipeline/gooaye.py` | 股癌 Podcast 各集提到的個股（關鍵字比對非官方逐字稿，只留代號、次數與一句短引文）|
| `pipeline/build.py` | 產生 `site/data/*.json` |
| `site/` | 前端（原生 HTML/CSS/JS，無相依套件）|

## 方法與限制

- **回測**：還原股息的調整收盤價；月底產生訊號、下一個交易日收盤成交；單邊成本 0.1%。
- **存活者偏差**：股票池是今天的大型股，選股策略的絕對報酬偏高，應與「股票池等權重」比較。
- **券商準確度**：每次升評／降評／初評後約 6 個月，該股相對股票池平均的超額報酬，方向正確算命中。
  Yahoo 只提供券商名稱，沒有個別分析師姓名。
- **評等歷史**：2019 年以前不完整。

加新策略：在 `pipeline/backtest.py` 寫一個回傳目標權重 DataFrame 的函式，加進 `STRATEGIES`。

## Alpha 選股

`pipeline/alpha.py` 定義十個選股規則（動能、趨勢、均值回歸、分析師三類訊號與綜合評分），
每個規則各挑目前分數最高的 10 檔，並以「每月換股、隔日成交、單邊 0.1% 成本」回測五年，
結果寫到 `site/data/alpha.json`。基準是股票池等權重，因為股票池本身有存活者偏差。
