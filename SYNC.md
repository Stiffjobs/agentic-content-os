# 共用核心與品牌工作區

獨立 Git 專案的 `main` 是發行來源。更新共用功能時在這裡改，提交前用隔離副本測試。只有已提交到本機 `main` 的版本會送到已登記的工作區。其他分支、尚未提交的修改和遠端尚未拉回的版本不會自動上線。

| 管理位置 | 範圍 |
|---|---|
| 共用核心 | `tools/content_core.py` 的開場分類、實驗評分、斷路器和留言判定，`tools/feedback.py` 的觀測、排序、額度和選稿，`tools/creative_learning.py` 的公式、對照研究、影片診斷和分數校準 |
| 共用流程 | `SKILL.md`、[回饋流程](workflows/feedback.md)、`tools/maintenance.py`、`tools/rotate_logs.py` 和 `workflows/01` 至 `07`、[Git 部落格](workflows/07-blog.md) 與 `tools/blog.py`、`tools/blog_search.py`（僅在品牌設定後啟用）、[創意測試](workflows/creative-tests.md)、[動畫流程](workflows/animation.md)、`tools/opuscar.py`、[音訊流程](workflows/audio.md)、`tools/audio_timing.py` 及其共用測試。既有排程按任務讀取對應文件 |
| 品牌工作區 | `tools/brand_policy.py`、平台與產品檢查、專屬工具、帳號與權限、北極星、每日策略、草稿、成效資料和排程時段 |

品牌端的 CLI 保留各自的輸入格式與檢查，呼叫版本一致的共用程式。新增一個共用介面時先保持舊呼叫相容。需要改本地欄位或平台行為時，另外更新相應的品牌介面和測試。只在母版調整共用演算法與流程，勿直接改受管副本。桌面 Starter Kit 另接收模板工具與說明，保留自己的設定及資料。

## 在母版操作

```sh
python3 tools/sync_core.py status
python3 tools/sync_core.py check
python3 tools/sync_core.py sync
python3 tools/sync_core.py installed
```

`status` 比對 `main` 與已安裝檔案。`check` 在各自的臨時目錄執行測試。`sync` 對所有目標先檢查差異，再測試和更新。`installed` 核對上次成功安裝的版本。各品牌測試只複製自己的必要樣本，結束即清除。程式不連線、不發文，也不跨品牌複製設定或成效。

這台機器的母版使用本地 `post-commit` 和 `post-merge` Git hooks，在 `main` 提交或合併後執行 `sync`。既有社群任務開始前也會補查。無變更時僅核對版本和雜湊。更新被拒絕時，先用 `installed` 確認上一版完整。拒絕原因未排除前不可覆寫本地修改。寫入途中出錯會復原，若程序中斷，下次啟動時會先復原。需退回已發布版本時，在母版用 `git revert` 建立修正提交並重新驗證。

## 斷路器複查

[夜間流程](workflows/04-nightly-analytics-coach.md#breaker)直接讀取各品牌的發文觀測。舊版手填連續失敗篇數無法觸發暫停。每輪先核實觀測，只有具完整品牌權限的任務能更新狀態。排程引用共用流程，不另存份數與時間門檻。

## 本地講者資產

共用 `tools/presenter.py` 提供選角、套用與檢核。每個品牌另在自己的 `assets/ig-host/` 建立 STYLE.md、style.json、identity.json、brand.js 與對應版本的 host.js。只有共用程式與測試跟著 release 分發。空白範本不預載任何品牌講者。格式可參考 `tools/test_opuscar.py` 的 presenter_fixture。先核准本地造型、圖示、配音和版本，依 [動畫流程](workflows/animation.md#品牌講者) 使用。每次更動造型要保留舊版並更新本地雜湊。

## 新增工作區

從乾淨的 Starter Kit 建立新品牌，依 [BOOTSTRAP](./BOOTSTRAP.md) 配置授權與目標。確認 `tools/brand_policy.py` 和本地測試已適配。用 `python3 tools/sync_core.py register /absolute/path/to/brand` 登記。已有同名檔案且內容不同時先審查，不強制覆蓋。`--template` 限純模板副本使用。登記不會建立新排程或授權對外操作。

目標登記、最後成功的雜湊與未完成寫入的復原紀錄只存在母版的 `.git/content-os/`。本機 hooks 和品牌路徑不進版本庫。換機時須重新登記和安裝 hooks。品牌端保留上次成功發行的本地檔案。每台製作機另執行一次 `python3 tools/opuscar.py install` 和 `python3 tools/audio_timing.py install`，本機共用固定版本的外部庫。影片專案與動態紀錄只存在各品牌工作區。

每日維護在品牌端執行 `python3 tools/maintenance.py KEY`。KEY 限已授權的 Instagram，省略時略過影片檢查。另有啟用 Search Console 的品牌會在一般維護時依[流程 07](workflows/07-blog.md)取回搜尋摘要。`state/maintenance.json` 記錄各項最近成功時間、筆數、清理位元組與錯誤類別。新的一天、距上次成功滿 24 小時或執行失敗時補跑。成品核對和入帳見[動畫回收流程](workflows/animation.md#回收)。
