# Reels 動畫選擇與製作

本機共用 [Lemo-Opuscar by Lemomo (LemoLab)](https://github.com/lemomo-ai/lemo-opuscar)，每個品牌在自己的工作區製作。只使用獲准的素材和服務。原版文件、圖片、音樂、範例及第三方資產依[各自授權](https://github.com/lemomo-ai/lemo-opuscar/blob/439b98af08b04400f8fd8a8dd19cd773c0c96532/LICENSE)留在庫內，勿抄入共用技能或把示範片當成品。

## 一次安裝，按需載入

新機由維護者在母版執行 `python3 tools/opuscar.py install`。需要 Git、Node 20+、ffmpeg 7+、Python 3.11+ 或 uv。安裝指定版本和核心渲染套件。另依[音訊流程](audio.md)安裝 librosa。工作區執行 `python3 tools/opuscar.py status` 檢查版本和風格數量。排程不更新外部版本、不新增付費服務或授權。安裝失敗時記錄缺口，維持可執行的文字工作，不沿用上一支模板交差。

## 先選動作，再選風格

1. 遵守工作區的帳號、品牌、版型、分工、語音和停製規則。確認斷路器允許後，一般有聲動畫用 `voiced_reel`。品牌專用固定版型只在有明確測試理由時才選，依本地流程製作，不能連續套用或改名避重。先看最近已發、排程和製作中的實際畫面，包含尚無標籤的歷史影片。
2. 先用一句話描述動作要解釋什麼。交接可讓一個物件沿輸送帶經過不同工序，數字比較可讓同單位的實體堆疊，失誤教學可用一次選錯再重試的互動情境；若題材是明確的改稿、Prompt 優化、帳單精簡或流程改造，可選 `payoff: live_edit` 採用單一活體卡片原地演進：主體卡片固定在螢幕上半部，舊版縮淡劃刪除線留在原地，逐拍同框寫入新版並勾選右側步驟，下半部舞台專做當前這一步的圖解或證據，避免頻繁清屏換頁。真實操作仍須用已查證畫面或明確標示示意，不能杜撰介面、數字或結果。
3. 執行[創意測試](creative-tests.md)的 `pick`。依情境與證據挑適合的風格，避開最近四個已用或預留風格，及最近兩種動態手法。候選再用本帳號相近情境的 48 小時成效選擇。若附近還有未記錄的排程，用 `--avoid swiss-motion blueprint` 等相近風格排除整類。日期調換時重新核對相鄰作品。
4. 預設名單適用於以程式繪製的短片。用 `python3 tools/opuscar.py catalog` 看完整清單。有充足證據和素材才指定其他候選，例如 `--styles paper-popup microgame assembly-line-diagram`。先核對所需影像、資料、權利、套件和預算。若候選全被排除，換適合的手法或延後，不清空歷史。
5. 讀取選稿輸出的 `action.motion`、`opuscar.guide` 與 `opuscar.alternatives`。看兩種不同的分鏡方向，確認主體、鏡頭路徑、場景轉換至少兩項與上一支有實質差別。只換配色、字型、圖片或片頭不算。風格不合就重新縮小候選再選，禁止自行覆寫標籤。

## 品牌講者

`python3 tools/opuscar.py catalog` 也列出本地設定的講者（`family=presenter`）。沒有講者的工作區維持原流程，禁止借用其他品牌的人物、識別或聲音。

1. 只在品牌策略允許且通過斷路器時使用。先核對正式排程、在製影片和 `python3 tools/opuscar.py presenter KEY YYYY-MM-DD`。日期為預定發布的品牌當地日期。已佔時段或前後三支有講者時順延。一般版略過講者參數。
2. 選講者時在原 `feedback.py pick` 指令加 `--presenter SLUG --date YYYY-MM-DD`。保留完整輸出。講者與場景動態分開，`--styles` 只填原動畫名稱，動態冷卻、評分與 action 原樣保留。
3. 依講者 guide、原動態指南與本地聲線製作。start 重新檢查後把本品牌 host.js、brand.js 和講者資料放進新專案。檢核字標、圖示、成片角色、口型、手勢及字幕位置。video 和 finish 讀取 `voice/cues.json` 的 voiceId。排程前再跑 `python3 tools/opuscar.py presenter KEY YYYY-MM-DD --project SLUG`（此處 SLUG 是專案名）。日期或角色有變重做選擇，絕不手改舊資料繞過檢查。
4. HOOK_LAB 原列記 `[host:v1]`（實際版本）或 `[host:none]`，已排只避重，實發才回收。24h、48h 分開看同窗 3 秒留存、整體完播、可歸因追蹤與品牌目標，缺資料留待查。控制其他變因再比較講者有無出鏡。

## 交給品牌的影片設計者

把完整 pick JSON 暫存於品牌本地。KEY 替換成帳號代碼，SLUG 是不含個資的新專案名。

```sh
python3 tools/opuscar.py start KEY SLUG < pick.json
# 先匯出已對齊時間軸的旁白與配樂分軌
python3 tools/audio_timing.py map video/SLUG --fps 24
# 由實際剪輯產生 audio-cues.json
python3 tools/audio_timing.py check video/SLUG --fps 24
python3 tools/opuscar.py stills KEY SLUG 0.5 2 4
python3 tools/opuscar.py video KEY SLUG --fps 24
python3 tools/opuscar.py finish KEY SLUG --fps 24 --cover 0.5
```

- 分步執行。start 重新檢查權限、斷路器及避重，建立 `video/SLUG/opuscar.json` 預留風格。不能覆蓋既有專案。已建好的專案直接接續。預留不計入實驗成效。
- 從輸出的 library 讀 DIRECTOR.md、TECHNIQUE.md、core/README.md 和選中的 STYLE.md。只取創作及技術指引，沿用本地審批、安全和事實規範。先在專案寫 TREATMENT.md，記錄三種結構、選擇理由、各拍的實際證據、音畫時間與鏡頭。依品牌口播重新為 1080×1920 構圖，確保第一幀完整可讀。不要拉伸橫片或沿用上一支的場景元件。
- 先讀[分軌和剪點對齊流程](audio.md)。用 audio-cues.json 控制實際動畫，video 和 finish 都會執行檢查。
- 在專案寫原創 index.html。用 Canvas、SVG 或 WebGL 建立場景，資源由 /core/ 或 /node_modules/ 引用。設定 window.DUR 秒數，window.render(t) 可跳至任意時間重繪，字型及素材完成載入才把 window.READY 設為 true。讓動作講清楚因果。避免用整張圖的平移放大代替物件運動。
- stills 自動加入第零秒，另傳各段關鍵秒數。逐張檢查靜音可讀性、裁切和動作，核對口播節奏與字幕。video 只產生無聲畫面。依品牌既有程序聽檢配音，在專案放好等長的 out/mix.wav，再用相同 fps 執行 finish。封面秒數取自真實影片。檢查 out/reel.mp4、out/frame0.png、out/seg0.png、各段圖和實際聲音。禁止上傳中間檔。
- finish 取五幀與本帳號最近四個本地完成專案比對邊緣分布。至少四幀相似度達 0.94 時回傳 reviewLayout。標記後先暫停，並排檢查，重複就重做分鏡。未標記仍須人工看過動態和相鄰舊片。此檢查無法自行辨別所有視覺風格。

## 回收

確認實際發布的檔案與專案成品一致後，以 `python3 tools/feedback.py record KEY --project SLUG` 記錄單筆原始 action，含 motion、prediction、實際發布時間 at 和 slot。已記帳但漏綁可核對後重送相同紀錄。檔案、帳號或動作無法對應就保留待查，不得為了清理改寫實績。

接著執行 `python3 tools/maintenance.py KEY --after-post`。清理只處理帳本、專案與檔案指紋相符的已發布影片，保留最近四支成品、未確認專案、舊版無憑證的影片及原始碼。若中斷，下一輪每日檢查會補做。

重算 `plan KEY --rank` 時，若測試動畫，候選只改 motion，其餘欄位固定。若測試口播、畫面字或其他因素，使用同風格的歷史對照，必要時待冷卻結束以 `--styles` 指定。缺少可比對照就留作觀察。依 48 小時合格行動、可歸因轉換與負面回饋調整下次選擇，留存只協助定位問題。勿把風格分數跨品牌搬用。
