# TODO

## Current

**Doing:** 網站已上線 https://xpick-ed.github.io/stock_analysis/ （repo 已改為公開，GitHub Pages 由 Actions 部署，
交易日開盤前與收盤後各自動更新一次）。七個分頁：總覽、Alpha 選股、分析師觀點、名家持股（SEC 13F）、股癌、策略回測、個股。

**Next:**
- Alpha 選股頁（`pipeline/alpha.py`）：十個選股規則各挑前 10 檔 + 五年回測，基準是股票池等權重。
  規則是先選定再回測、全部照實列出（「接近 52 週新高」大輸）。加規則：在 `make_rules` 的 `base` 加一列。
- 已向使用者提出但尚未做的「更專業」建議：擴大股票池到 S&P 500 並處理存活者偏差、每月把選股名單存檔做
  實盤追蹤紀錄、自選股/持股頁、通知（升評或名單變動）、財報日與估值資料、PWA。等使用者挑。
- 頁首有「立即更新」按鈕：用瀏覽器 localStorage 裡的 GitHub fine-grained 權杖（只給 stock_analysis、Actions 讀寫）
  觸發 workflow_dispatch，跑完自動重新載入。權杖不進 repo，每台裝置要各設定一次。
- 排程（cron）到 2026-12-02 為止還沒有自己觸發過（12/2 13:00 UTC 那次沒跑；手動觸發與 push 觸發都正常）。
  下次開工先用 `gh run list --event schedule` 確認；若一直沒跑，改用外部排程打 workflow_dispatch。
- 股癌分頁已上線：來源是粉絲站 whatmkreallysaid.com 的非官方逐字稿（robots.txt 允許、聲明限非商業使用），
  目前只做關鍵字比對（提到誰、幾次、一句短引文），不判斷多空。要做「看多/看空摘要」需要 LLM API 金鑰，待使用者決定。
  該站比節目晚約一到兩週更新。別名表在 `pipeline/gooaye.py` 的 `ALIASES`，重掃全部集數用 `GOOAYE_REFRESH=1`。
- 個別分析師資料：Yahoo 只有券商層級。候選 Benzinga（文件確認有 analyst_name、ratings_accuracy）、
  FMP（TipRanks 資料）；定價未查證，待使用者決定。
- Seeking Alpha：條款第 6 條禁止自動擷取，不做爬蟲。可做「手動匯出 → 匯入」，需要一份匯出檔樣本。
- Pershing Square（Ackman）最新 13F 停在 2026-05，超過 200 天被略過；確認是否改用別的申報主體。

**Blockers:** 無。
