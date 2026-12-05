# ✨ 迎力(盈利)小宇宙 — 專案開發進度與交接記憶總檔

> **最後盤點更新日期**：2026-12-05
> **交接說明（給未來的工程師或 AI 助理）**：當需要繼續維護或擴充「迎力小宇宙」／「迎力(盈利)小宇宙」時，閱讀本檔案即可 100% 掌握系統架構、檔案位置、理財規則、試算表結構、API 路由與歷次開發進度。本機完整密鑰與雲端後台入口另存於桌面 `Sandy_數位專案與密鑰總表.md` 與 `Sandy_數位專案總管中心.html`。

---

## 1. 專案基本資訊與系統架構
- **正式專案名稱**：`迎力(盈利)小宇宙`（簡稱「迎力小宇宙」；取自「迎」昕＋「力」宇，諧音「盈利」）
- **家庭成員與角色**：
  - 媽媽：**Sandy**（系統管理員與投資帳戶代管人，LINE 綁定指令：`我是媽媽 0225`）
  - 姊姊：**迎昕**（目前大四餐廳打工，預計 2027/07 大學畢業，畢業後全住汐止大房；回汐止刷媽媽卡去全聯買全家食材歸家庭公費；LINE 綁定指令：`我是迎昕` / `我是姊姊 迎昕`）
  - 弟弟：**力宇**（2026/11 志願役入伍，隔週假日回家；LINE 綁定指令：`我是力宇` / `我是弟弟 力宇`）
- **LINE 官方帳號**：`@077zggzv`（原「爸爸照顧小秘書」升級轉用，已部署宇宙紫金風 6 格圖文選單）
- **雲端部署架構**：
  - 以 Flask Blueprint（`family_bp`，`url_prefix="/family"`）掛載於主專案 `line_bot/app.py`
  - 雲端主機（Render）：`https://sandy-line-bot.onrender.com`
  - LINE Webhook URL：`https://sandy-line-bot.onrender.com/family/callback`
  - GitHub 倉庫：`https://github.com/sandyhuang0225-boop/sandy-Line-bot`（子目錄 `family_home/`）

---

## 2. 本機程式碼與檔案清單
本機專案根目錄：`C:\Users\Sandy Huang\OneDrive\Desktop\line_bot\family_home\`

| 檔案路徑 | 說明與職責 |
| :--- | :--- |
| `family_home/family_app.py` | Blueprint 後端主程式（約 1,760 行）：LINE Webhook 訊息／圖片處理、Google Sheets 讀寫、收據與子女券商截圖 Gemini Vision 辨識、所有 Web 路由與 JSON API |
| `family_home/templates.py` | 7 大手機版 RWD 網頁模板（`VAULT_HTML`、`CALCULATOR_HTML`、`LEARNING_HTML`、`HOME_LEDGER_HTML`、`CHARTER_HTML`、`MOM_SECRET_HTML`、`SIGN_CONTRACT_HTML`） |
| `family_home/__init__.py` | 匯出 `family_bp` 供上層 `line_bot/app.py` 註冊 |
| `family_home/README_迎力小宇宙.md` | 本交接記憶與開發進度總檔 |
| `family_home/avatar_family.jpg` | 宇宙紫金風全家福頭貼（1080×1080，源自桌面 `logo.jpg`） |
| `family_home/rich_menu_2500x1686.jpg` | 6 格宇宙紫金風圖文選單（2500×1686，源自桌面 `迎力6.jpg`） |
| `family_home/迎力小宇宙_附條件理財贈與與代管公約.html` / `.pdf` | 附條件理財贈與與代管公約正式排版檔與列印 PDF（桌面亦存有一份 PDF 副本） |
| `../stock_vision.py`（上層共用） | Gemini Vision 券商庫存損益／已實現損益截圖解析引擎（支援自動過濾買進列、批次去重） |
| `../app.py`（上層主程式） | 主 Flask 伺服器入口，負責將 `family_bp` 掛載至 `/family` |

---

## 3. 已拍板的核心理財與法務規則
1. **起跑公平原則**：
   - 每人紅包起跑本金 **350,000 元**（存放於迎昕、力宇各自名下證券戶，部分配置 `0050` 等標的、部分為交割戶現金，現階段由媽媽 Sandy 保管代操）。
   - 每人成年起跑額度 **868,000 元**（迎昕為大學四年學雜生活支持；力宇為每月固定定期定額 **18,000 元 × 48 期**＋尾款 4,000 元，未來若升學進修可核銷學費）。
2. **汐止家分攤標準（公開帳本 vs 媽媽隱藏愛心存摺）**：
   - 公開分攤標準：學生打工期 `$0`、假日回家型 `$6,000`（力宇）、全住小房 `$8,000`、全住大房 `$10,000`（迎昕畢業後）。
   - **🎁 媽媽秘密愛心存摺（僅 Sandy 可見，嚴格隔離孩子權限）**：孩子轉帳的家用在公開帳面計入補貼汐止家用並點亮「對家負責」打卡，但媽媽可一鍵選擇 100% 秘密回存至愛心存摺，留待未來買房成家驚喜開箱。所有對外／孩子端路由（`/vault`、`/home_ledger` 等）均設定 `include_secret=False`，絕不輸出隱藏欄位。
3. **終身學習獎勵金（兩姐弟一體適用、不限證照類型）**：
   - 大學畢業／高階證照 `$30,000`、中階證照／語檢 `$15,000`、技能進修／初階證照 `$5,000`（媽媽可於總控台彈性核定實發金額）。
4. **帳戶解鎖與附條件贈與邊界條款**：
   - 解鎖條件：年滿 **30 歲**，或因買房頭期款／成家／進修創業經媽媽書面或系統同意。
   - **禁止擅自動用紅線**：代管期間內屬民法「附負擔／附條件贈與」，未滿解鎖條件前，子女不得自行掛單變賣持股、擅自提領交割戶本金與配息、或私自變更密碼解綁代管權限；並透過 `/family/sign` OKSIGN 電子簽署留存三方合意紀錄。

---

## 4. Google 試算表資料結構
串接試算表：《`V1sandy宅安心包租財務總覽`》（Sheet ID：`1s49ElQXNZxvUcBqWwY8QU_WB5P9pii8j35ts3TCs_gQ`）

| 分頁名稱 | 欄位與功能說明 |
| :--- | :--- |
| `小宇宙_成員與設定` | 品牌名稱、紅包本金、迎昕／力宇目前實放本金、成年額度、力宇定期定額進度、房貸／管理費、獎勵金級距、解鎖條件、預期年化報酬率（CAGR） |
| `小宇宙_子女金庫與持股` | 迎昕與力宇持股明細（含上市 `GOOGLEFINANCE` 與上櫃即時股價）、均價、股數、交割戶現金餘額，及 K 欄「`計息起算日`」 |
| `小宇宙_子女已實現與配息紀錄` | 記錄媽媽代管賣股之已實現淨獲利（含 K 欄「`買進起算日`」）與公開除息日曆自動派息／回補之 ETF 稅後現金股利明細 |
| `小宇宙_養家月度帳本` | 汐止家每月固定房貸（`58,900`）、管理費（`7,307`）、水電瓦斯網路與全聯食材公費明細 |
| `小宇宙_家用打卡與隱藏存摺` | A–F 欄為公開家用轉帳打卡狀態；G–I 欄為媽媽秘密回存金額與去向（嚴格限 `/family/mom_secret` 讀取） |
| `小宇宙_學習獎勵紀錄` | 子女線上提交之學習獎勵申請、審核狀態與實發獎金紀錄 |
| `小宇宙_成員LINE綁定` | LINE `user_id` 與成員角色（`Sandy` / `迎昕` / `力宇`）綁定表 |
| `小宇宙_家庭契約簽署紀錄` | 首次簽署時自動建立；記錄防偽簽署編號（`OKSIGN-FAM-...`）、簽署人、契約名稱、時間與同意狀態 |

---

## 5. 線上網址、API 路由與 LINE 指令速查

### A. 網頁路由（前綴 `https://sandy-line-bot.onrender.com/family`）
- **媽媽秘密總控台（需金鑰）**：`https://sandy-line-bot.onrender.com/family/mom_secret?key=sandy_mom_0225`
- **迎昕成長金庫**：`https://sandy-line-bot.onrender.com/family/vault?role=迎昕`
- **力宇成長金庫**：`https://sandy-line-bot.onrender.com/family/vault?role=力宇`
- **先存後花計算器**：`https://sandy-line-bot.onrender.com/family/calculator`
- **學習獎勵基金**：`https://sandy-line-bot.onrender.com/family/learning`
- **家庭透明帳本**：`https://sandy-line-bot.onrender.com/family/home_ledger`
- **家庭理財公約**：`https://sandy-line-bot.onrender.com/family/charter`
- **OKSIGN 家庭契約親簽頁**：`https://sandy-line-bot.onrender.com/family/sign`
- **手動同步即時股價 API**：`POST /family/api/sync_prices`（同步上市 `GOOGLEFINANCE` 公式與上櫃如 `00679B` 即時價）
- **健康檢查／頭貼靜態路由**：`/family/health`、`/family/avatar.jpg`

### B. 後端 JSON API 清單
- 公開／成員操作：
  - `POST /family/api/calc_transfer_notify`：孩子於「先存後花計算器」確認轉帳（第一桶投資存金＋第二桶家用）後，一鍵回報並推播專屬對帳卡片給媽媽 LINE
  - `POST /family/api/learning_apply`：提交學習獎勵申請並推播通知媽媽
  - `POST /family/api/add_expense`：網頁端新增汐止養家公費支出
  - `POST /family/api/sign_contract`：提交 OKSIGN 家庭契約電子親簽並通知媽媽
- 媽媽管理員專用（均驗證 `ADMIN_KEY`）：
  - `POST /family/api/mom_confirm_checkin`（及 LINE `確認家用|...`）：媽媽一鍵對帳確認後，自動四向連動更新【個人成長金庫現金＋家庭透明帳本分攤＋媽媽秘密愛心存摺＋LINE 通知孩子】
  - `POST /family/api/mom_add_secret`：手動新增一筆媽媽秘密愛心存摺紀錄
  - `POST /family/api/mom_update_holding`：更新子女持股股數、均價或交割戶現金
  - `POST /family/api/mom_update_dca`：更新力宇 86.8 萬定期定額已完成期數
  - `POST /family/api/mom_approve_learning`：核准／調整子女學習獎勵金額並推播通知孩子
  - `POST /family/api/mom_add_child_profit`：手動新增子女賣股已實現獲利或 ETF 配息紀錄
  - `POST /family/api/mom_vision_parse` ＆ `POST /family/api/mom_vision_commit`：總控台網頁批次上傳子女券商截圖 AI 辨識與去重寫入

### C. LINE 聊天室快捷指令（`@077zggzv`）
- **身分綁定**：`我是迎昕`、`我是力宇`、`我是媽媽 0225`、`切換身分`
- **日常記帳與打卡**：
  - 直接傳送**發票／收據照片**：Gemini AI 自動辨識品項與金額記進養家帳本
  - 輸入 **`全聯 850`**、**`買菜 620`**、**`電費 1850`** 等「關鍵字＋金額」：1 秒寫入養家帳本
  - 輸入 **`我已轉帳本月家用`**：建立本月打卡並推播確認卡給媽媽
- **媽媽限定 AI 券商截圖記帳（支援庫存／已實現／股利配息 3 合 1）**：
  - 輸入 **`記迎昕股票`** 或 **`記力宇股票`**（開啟 10 分鐘截圖辨識模式）→ 連傳多張「庫存損益」、「賣股已實現」或「**股利／配息明細**」截圖 → 點卡片「**🚀 全部待確認一次寫入**」自動去重入帳；輸入 **`退出記股票`** 恢復一般收據模式。

### D. Render 環境變數設定項（支援雲端無縫覆蓋）
- `FAMILY_LINE_CHANNEL_ACCESS_TOKEN`：`@077zggzv` Channel Access Token
- `FAMILY_LINE_CHANNEL_SECRET`：`@077zggzv` Channel Secret
- `FAMILY_SHEET_ID`：Google 試算表 ID
- `FAMILY_ADMIN_KEY`：媽媽秘密總控台網址金鑰（預設 `sandy_mom_0225`）
- `FAMILY_MOM_PASSCODE`：媽媽 LINE 綁定尾碼（預設 `0225`）
- `GEMINI_API_KEY`：收據 OCR 與券商截圖視覺辨識共用金鑰
- `GOOGLE_APPLICATION_CREDENTIALS_JSON`：Google Service Account 憑證 JSON

---

## 6. 開發進度里程碑（Git 版本紀錄對照）
- **2026-12-02｜初版架構上線（`ba48b6b`）**
  - 建立 `family_home` Flask Blueprint 並掛載於 `/family`，完成 Google Sheets 分頁讀寫、LINE 身分綁定、金庫／計算器／學習獎勵／養家帳本／理財公約／媽媽秘密愛心存摺初版。
- **2026-12-03 19:00｜品牌定名與宇宙紫金視覺升級（`3084229`、`ccd7f0f`）**
  - 統一品牌名稱為「**迎力(盈利)小宇宙**」，完成全家福頭貼與 6 格宇宙紫金風圖文選單上線。
- **2026-12-03 21:34–22:40｜子女已實現損益／配息追蹤 ＋ Gemini 券商截圖 AI 記帳（`5d99a25`、`90b4195`、`6f79a17`、`f0a6f09`）**
  - 新增 `小宇宙_子女已實現與配息紀錄` 分頁與金庫戰績卡片（含報酬率 `%` 與配息統計）。
  - 支援媽媽透過 LINE（`記迎昕股票`／`記力宇股票`）與秘密總控台網頁批次上傳券商截圖，自動過濾買進列、比對重複紀錄後一鍵入帳。
- **2026-12-03 23:17–23:20｜附條件贈與紅線條款 ＋ OKSIGN 手機電子親簽系統（`9cd3f8a`、`07094bc`）**
  - 於理財公約加入「附條件贈與・未達解鎖條件禁止擅自動用」規範，產出正式版公約 HTML／PDF。
  - 新增 `/family/sign` 手機 OKSIGN 電子親簽頁與 `小宇宙_家庭契約簽署紀錄` 分頁，支援一家三口線上親簽存證並即時通知媽媽。
- **2026-12-05｜上市／上櫃即時現價同步 ＋ 公開除息日曆全自動派息引擎 ＋ 含息真實報酬率升級**
  - 完成本機檔案、Git 狀態、路由與桌面總管中心交叉核對並建立完整交接檔。
  - 升級 `stock_vision.py` 與 `family_app.py`：支援上市（`TPE:`）與上櫃（`TWO:`，如 `00679B`）即時股價自動同步，以及預估全年**稅後領息收入**（自動判斷單次給付達 `20,000` 元扣繳 `2.11%` 二代健保補充保費與匯費）。
  - 建置 **「公開除息日曆・全自動派息引擎（`auto_accrue_child_dividends`）」** 並鎖定 **「帳戶資金守恆公式（`實放本金 + 含息總獲利 ＝ 帳上總資產`）」**：
    - **迎昕**：依 `2025-03-01` 建倉起算回補 19 筆歷年配息（`+37,702` 元），補齊 5 筆賣股反推成本（已實現 `+81,616` 元 / `+41.0%`），並補足尾款 `+92,241` 元使媽媽實放本金達 **`350,000` 元全額到位**（交割戶現金 `164,564` 元）。
    - **力宇**：`2026-07` 後建倉過往配息為 `0` 元（已實現 `+8,896` 元 / `+7.7%`），補足尾款 `+29,954` 元使媽媽實放本金達 **`350,000` 元全額到位**（交割戶現金 `53,844` 元；暫放富邦之 10 萬元另行歸還媽媽）。
    - 自 2027 年起，現有庫存每次遇到除息日皆會全自動寫入配息紀錄並同步加計交割戶現金，確保除息日總資產與含息真實總報酬率 `%` 永遠零失真。
  - 同步支援券商／集保 e 存摺「股利明細截圖」Gemini AI 辨識入帳（`mode = "dividends"`）。

---

## 7. 後續待辦與收尾微調清單
- [x] 已更新迎昕、力宇實際持股與交割戶現金，並開啟上市＋上櫃即時現價自動同步。
- [x] 已啟動「公開除息日曆自動派息引擎」，完成歷史已賣出＆現有持股配息回補，並支援 2027 年起自動計息入帳。
- [ ] 確認 LINE Official Account Manager 後台已將 `@077zggzv` 顯示名稱設為「迎力(盈利)小宇宙」並套用全家福頭貼。
- [ ] 邀請 Sandy、迎昕、力宇於 `/family/sign` 完成「附條件家庭理財贈與與代管契約」OKSIGN 電子親簽。
