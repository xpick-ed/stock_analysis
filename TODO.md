# TODO

## Current

**Doing:** 第一版完成 — 資料管線（股價、分析師、12 策略十年回測）＋四分頁靜態網站，桌面與手機都測過。

**Next:**
- 啟用 GitHub Pages（Settings → Pages → Source: GitHub Actions），確認排程在 Actions 上抓得到 Yahoo 資料（未驗證，Yahoo 可能限制 GitHub IP）。
- 個別分析師資料：Yahoo 只有券商層級。候選來源 Benzinga（文件確認有 analyst_name、ratings_accuracy）、FMP（TipRanks 資料）；定價未查證，待使用者決定。
- Seeking Alpha：條款第 6 條禁止自動擷取，不做爬蟲。可做「手動匯出投資組合 → 匯入」，需要一份匯出檔樣本來確認欄位。

**Blockers:** 無。
