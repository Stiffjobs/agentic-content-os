# 讓純文字模型依實際聲音剪輯

`eval_creative.py beats` 在配音前估算台詞長度。配音後用本機 [librosa](https://github.com/librosa/librosa) 讀取波形。旁白段落、音樂節拍和聲音突然增強的位置各有用途。不要把腳本中的 beats、音量峰值或旁白音節直接當作音樂拍點。

## 設備和輸入

維護者每台機器執行一次 `python3 tools/audio_timing.py install`。使用 uv 建立獨立 Python 3.12 環境。需要 ffmpeg 和 ffprobe。兩個品牌各自在自己的工作區操作。排程只跑 status、分析和檢查。工具只讀本機媒體，最多 180 秒，輸出的是數字與狀態，不含字幕、帳號、聲紋或音檔。

單一素材可先執行 `python3 tools/audio_timing.py analyze TRACK --role music --fps 30`。純旁白改用 voice，成片或混音用 mix。分析單檔只輸出 JSON，不改原檔。專案的 PROJECT 代表 `video/SLUG`，下例以 24 fps 為例，實際可用 24、25、30、60。

1. 依本地政策核准口播後，按[口播合成](#口播合成)產生旁白。保留旁白 `out/voice.wav` 或既有 `audio/out/voiceover.wav`。有配樂時，從混音程式匯出加入人聲及音效前的 `out/music.wav`。保留剪輯後的速度、頭尾靜音和實際起點。各分軌以影片零秒起算。若使用程式生成伴奏，在相加前匯出 bed。最終混音使用 `out/mix.wav` 或 Remotion 既有的 `out/master_audio.wav`。兩套檔名同時存在時優先選前者，先排除舊檔。
2. 執行 `python3 tools/audio_timing.py map PROJECT --fps 24`。閱讀 `PROJECT/out/audio-map.json` 的 tracks。已知編曲速度才加 `--bpm 120`，用於比對而非強迫套用。從 map、check 到 Opuscar video、finish 都沿用同一設定。
3. 在 `PROJECT/audio-cues.json` 寫下實際剪點、轉場落點、字卡揭露和動作重音。從第 0 幀起算，記錄動作落地幀。讓渲染程式直接讀這份檔案，或由同一份時間軸匯出。Opuscar 可在 READY 前載入，Remotion 可從專案匯入或由各段 startFrame 和動效偏移量產生。不要另寫一份只為通過檢查的時間表。

```json
{"fps":24,"events":[{"frame":6,"sync":"beat"},{"frame":18,"sync":"accent"},{"frame":40,"sync":"pause"},{"frame":52,"sync":"phrase"},{"frame":64,"sync":"free"}]}
```

## 口播合成

共用預設的語音合成是 [ElevenLabs](https://elevenlabs.io)，用 `npx -y @elevenlabs/cli@latest` 呼叫，模型 `eleven_v4`。聲音代號、語言代碼和語速記在各品牌的 PLAYBOOK，不跨品牌共用。品牌另有核准的合成來源時依本地規定。

- 金鑰每台機器只存一份，放在 macOS 鑰匙圈的 `service=elevenlabs`、`account=api-key`，所有工作區共用，不必各自設定 `.env`。腳本用 `export ELEVENLABS_API_KEY="$(security find-generic-password -a api-key -s elevenlabs -w)"` 取用，已有同名環境變數時以環境變數為準。新機由維護者執行 `npx -y @elevenlabs/cli@latest onboard init` 取得金鑰後存入鑰匙圈。不要列印、貼出或寫進任何檔案。排程不執行登入，缺金鑰就停在待審。
- 整段口播一次合成，用 `text-to-speech convert_with_timestamps --voice-id ID --model-id eleven_v4 --language-code LANG --text SCRIPT`。不要逐句合成再拼接。輸出轉成 `out/voice.wav`，檔頭靜音保留原樣。
- 合成後執行 `forced-alignment create --file VOICE.mp3 --text SCRIPT`，取每句第一個字的開始時間作為 phrase 剪點。合成引擎回傳的時間戳以 0.04 秒為一格，單句可能偏 0.2 秒，只當第二讀數。兩者相差超過 3 幀的句子列入聽檢。
- 換聲音或重新合成後每句長度都會變。用新的對齊結果重排畫面、音效和配樂段落並重新渲染，不沿用舊時間軸，也不靠拉伸音檔去湊。
- 試新聲音時先用同一段開場台詞各合成一小段，選定後才合成整支。每次合成都計額度，試聽檔放在專案的 `voice/samples/`，不上傳。
- 下方的 map、check 和 verify 照常執行。對齊只說明字詞落在哪裡，咬字、外文詞讀法和語氣仍須聽檢。

## 選剪點

| sync | 依據與用途 |
|---|---|
| beat | 用 music.beats 中有聲音起點支持的拍子，適合動作落地。每個點都有 sec 和 frame，不能從 BPM 及零秒自行鋪滿。 |
| accent | 用 music.accents 中的明顯起音。strength 代表相對強度，不代表每小節第一拍。 |
| phrase | 用 voice.phrases 的有聲段起點配合旁白揭露。只能估計聲音邊界，不能辨認字詞。 |
| pause | 在 voice.pauses 的 start 到 end 幀之間轉場。重要台詞優先保持完整，字幕跟旁白。 |
| free | 刻意不對拍的鏡頭，保留創作空間。至少有一個實際可驗證的同步點。 |

只有混音時，mix 的起音只能作為參考，先找分軌。純旁白使用 phrase 或 pause。拍點過少、速度不穩或明顯衝突時，不能自行猜節拍或假設兩倍、半速。核對編曲和分軌，改用有證據的起音或語句。確認偏移時先查是否有前導靜音、裁切、變速、不同幀率或音樂版本差異。

## 修正與交付

- 執行 `python3 tools/audio_timing.py check PROJECT --fps 24`。查看 checks。moveFrames 為正要延後，負值要提前。例如第 21 幀對應第 18 幀，應提前 3 幀，即 125 毫秒。微調原始剪輯後重跑。beat、accent、phrase 容許一幀，pause 須在區間內。退出碼非零時停止交付，保留失敗原因，不能將錯誤改標為 free 來過關。
- Opuscar 在 video 前自動檢查並保存時間軸版本，finish 前核對版本、影片幀率、長度、分軌與混音的位置。剪點或分軌改動後要重新渲染。合成後再核對實際影音串流起點和波形。Remotion 等其他流程先跑上述 check，完成畫面和混音後再加 `--video PICTURE.mp4` 重跑，輸出成片後執行 `python3 tools/audio_timing.py verify FINAL.mp4 MASTER.wav --fps 30`，使用實際幀率。
- 時間表只會驗證列出的剪點。波形比對適合找整軌偏移，不能證明每個動作都正確。高重複性節奏、重度音效、過低音量或變速可能讓比對失準。保留原本的逐段畫面和聽檢要求。純文字模型交給具聽音能力的審核者核對咬字、爆音、音樂遮蔽和實際節奏。若無法聽檢，保持待審，不聲稱已聽過。
