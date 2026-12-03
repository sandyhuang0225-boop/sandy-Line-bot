# ✨ 迎力(營利)小宇宙 — 專案記憶檔與後續討論清單

> **給未來的自己（小 A）**：當 Sandy 說要繼續討論「迎力小宇宙」或「迎力(營利)小宇宙」時，讀完這份檔案即可 100% 恢復專案脈絡！

## 1. 專案基本資訊
- **正式專案名稱**：`迎力(營利)小宇宙`（簡稱「迎力小宇宙」；取自「迎」昕＋「力」宇，諧音「營利」）
- **家庭成員**：
  - 媽媽：**Sandy**（系統管理員與投資帳戶保管人，LINE 綁定指令：`我是媽媽 0225`）
  - 姊姊：**迎昕**（目前大四餐廳打工，2027/07 大學畢業，畢業後全住汐止大房；回汐止刷媽媽卡去全聯買全家食材歸家庭公費）
  - 弟弟：**力宇**（2026/11 志願役入伍，隔週假日回家）
- **使用之 LINE 官方帳號**：`@077zggzv`（原「爸爸照顧小秘書」回收再利用）
- **程式位置**：
  - Blueprint 主程式：`C:\Users\Sandy Huang\OneDrive\Desktop\line_bot\family_home\family_app.py`
  - 手機網頁模板：`C:\Users\Sandy Huang\OneDrive\Desktop\line_bot\family_home\templates.py`
  - 宇宙紫金風全家福頭貼：`family_home/avatar_family.jpg`（1080×1080，取自桌面 `logo.jpg`）
  - 6 格宇宙紫金風圖文選單：`family_home/rich_menu_2500x1686.jpg`（2500×1686，取自桌面 `迎力6.jpg`，已上傳設為 `@077zggzv` 預設選單）
  - 掛載於主系統 `line_bot/app.py` 的 `/family` 路徑，Webhook 為 `https://sandy-line-bot.onrender.com/family/callback`

## 2. 已拍板的核心理財規則
1. **起跑公平原則**：
   - 每人紅包本金 **350,000 元**（目前各自存放於迎昕、力宇自己的股票戶頭中，部分買 `0050`、部分為交割戶現金，現階段由媽媽 Sandy 保管操作）。
   - 每人成年起跑額度 **868,000 元**（迎昕為大學四年支持；力宇為每月固定定期定額 **18,000 元 × 48 期**＋尾款 4,000 元，未來想念書可核銷學費）。
2. **汐止家分攤標準（公開帳本 vs 媽媽隱藏愛心存摺）**：
   - 公開帳本：學生打工期 `$0`、假日回家型 `$6,000`（力宇）、全住小房 `$8,000`、全住大房 `$10,000`（迎昕畢業後）。
   - **🎁 媽媽秘密愛心存摺（僅 Sandy 可見，嚴格隔離孩子權限）**：孩子給的家用公開帳面上計入補貼汐止家用，但媽媽實際上不花他們的錢，透過秘密存摺悄悄 100% 幫他們回存，留待未來成家買房驚喜開箱。
3. **終身學習獎勵金（兩姐弟一體適用、不限證照類型）**：
   - 大學畢業／高階證照 `$30,000`、中階證照／語檢 `$15,000`、技能進修／初階證照 `$5,000`（媽媽可彈性核定）。
4. **帳戶解鎖原則**：滿 30 歲，或買房頭期款／成家／進修創業經媽媽同意。

## 3. Google 試算表結構（位於 `V1sandy宅安心包租財務總覽`）
- `小宇宙_成員與設定`：各項金額與規則參數
- `小宇宙_子女金庫與持股`：含 `GOOGLEFINANCE("TPE:0050","price")` 即時股價與交割戶現金餘額
- `小宇宙_養家月度帳本`：汐止家房貸 `58,900`、管理費 `7,307`、水電與全聯食材公費明細
- `小宇宙_家用打卡與隱藏存摺`：前段為公開打卡狀態，後段（G–I 欄）為媽媽秘密回存紀錄（絕不對孩子頁面輸出）
- `小宇宙_學習獎勵紀錄`：學習獎勵申請與核發紀錄
- `小宇宙_成員LINE綁定`：LINE User ID 與成員角色對應

## 4. 線上網址速查
- 媽媽秘密愛心存摺＆手機一鍵更新 0050 股數：`https://sandy-line-bot.onrender.com/family/mom_secret?key=sandy_mom_0225`
- 迎昕金庫：`https://sandy-line-bot.onrender.com/family/vault?role=迎昕`
- 力宇金庫：`https://sandy-line-bot.onrender.com/family/vault?role=力宇`
- 先存後花計算器：`https://sandy-line-bot.onrender.com/family/calculator`
- 學習獎勵基金：`https://sandy-line-bot.onrender.com/family/learning`
- 家庭透明帳本：`https://sandy-line-bot.onrender.com/family/home_ledger`
- 家庭理財公約：`https://sandy-line-bot.onrender.com/family/charter`

## 5. Sandy 有空後的待辦微調項目
- [ ] 在 LINE Official Account Manager 後台將 `@077zggzv` 改名為「迎力(營利)小宇宙」並換上全家福頭貼。
- [ ] 在 `@077zggzv` 輸入 `我是媽媽 0225` 完成綁定並實測 6 格按鈕。
- [ ] 查核迎昕、力宇股票戶頭中實際的 `0050` 股數與交割戶現金，透過手機總控台一鍵更新（取代目前 2,500 股範例值）。
- [ ] 依試用感受微調文案、視覺或規則。
