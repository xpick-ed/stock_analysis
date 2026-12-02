# TODO

## Current

**Doing:** 網站已上線 https://xpick-ed.github.io/stock_analysis/ （repo 已改為公開，GitHub Pages 由 Actions 部署，
交易日開盤前與收盤後各自動更新一次）。五個分頁：總覽、分析師觀點、名家持股（SEC 13F）、策略回測、個股。

**Next:**
- 股癌：RSS 的節目說明只有業配文、沒有個股內容，要取得觀點必須把音檔轉逐字稿再摘要。
  待使用者決定是否做（語音轉文字 + LLM 摘要的成本，以及公開網站上轉述他人內容的範圍）。
- 個別分析師資料：Yahoo 只有券商層級。候選 Benzinga（文件確認有 analyst_name、ratings_accuracy）、
  FMP（TipRanks 資料）；定價未查證，待使用者決定。
- Seeking Alpha：條款第 6 條禁止自動擷取，不做爬蟲。可做「手動匯出 → 匯入」，需要一份匯出檔樣本。
- Pershing Square（Ackman）最新 13F 停在 2026-05，超過 200 天被略過；確認是否改用別的申報主體。

**Blockers:** 無。
