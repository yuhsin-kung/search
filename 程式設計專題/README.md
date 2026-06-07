# 影劇說書人

這個專題是一個命令列工具，用來搜尋電影、影集與動漫作品，整理作品介紹，並嘗試從 YouTube 解說影片、官方網站單集簡介、Wikipedia episode list、Fandom episode guide 等資料來源產生完整劇情精華。

## 功能

- 搜尋電影、影集、動漫作品候選清單
- 合併 TMDB 與 AniList 等不同來源的重複結果
- 支援熱門清單與隨機推薦
- 使用 Gemini 產生繁體中文作品介紹與劇情精華
- 使用本機 SQLite 快取已產生過的介紹與劇情精華
- 可下載 YouTube 音訊並交給 Gemini 建立逐字稿
- 可從官方網站、Wikipedia、Fandom 抓取單集簡介作為第二則備援資料來源
- 內建別名與季數判斷，改善動漫搜尋結果

## 需求

- Python 3.11 以上
- `uv`
- `yt-dlp`，只在啟用 YouTube 音訊逐字稿流程時需要
- TMDB API key，設定在環境變數 `TMDB_API_KEY`
- Gemini API key，設定在環境變數 `GEMINI_API_KEY`

## 安裝

```powershell
uv sync
```

如果尚未安裝 `uv`，請優先使用 `winget` 安裝。

## 執行

```powershell
uv run python search.py
```

完整流程計時版：

```powershell
uv run python search_flow_timed.py
```

單集簡介抓取工具：

```powershell
uv run python episode_summary_finder.py
```

YouTube 音訊逐字稿耗時測試：

```powershell
uv run python test_youtube_transcript_timing.py "YouTube 影片網址"
```

## 環境變數

```powershell
setx TMDB_API_KEY "你的 TMDB API key"
setx GEMINI_API_KEY "你的 Gemini API key"
```

選用設定：

```powershell
setx USE_YOUTUBE_AUDIO_TRANSCRIPT "1"
setx TRANSCRIPT_NAME_HINTS "角色名A,角色名B"
setx HOMOPHONE_TERM_HINTS "錯字=>正字,錯詞=>正詞"
```

## 本機資料庫快取

程式會把已產生過的第一則作品介紹與第二則劇情精華存到：

```text
.cache/answer_cache.sqlite3
```

程式產生第一則作品介紹或第二則劇情精華後，會先把結果顯示出來，接著詢問是否要存進本機資料庫。輸入 `y` 才會儲存；直接按 Enter 或輸入其他內容就不儲存。

下次查到同一部作品、同一季、同一組資料來源，且之前有選擇儲存時，會優先從本機資料庫讀取，避免重複呼叫 Gemini、YouTube 與外部資料來源。

也可以從主選單選擇「手動新增資料庫內容」，直接輸入第一則作品介紹或第二則劇情精華。手動資料和程式自動儲存的資料會放在同一個 SQLite 檔案中，但會用 `manual_basic_intro`、`manual_story_summary` 類型區分。查詢時會優先使用手動輸入的內容。

貼上手動內容後，輸入單獨一行 `.END` 結束。

如果想改快取資料庫位置，可以設定：

```powershell
setx ANSWER_CACHE_DB "C:\path\to\answer_cache.sqlite3"
```

如果想重新產生內容，刪除 `.cache/answer_cache.sqlite3` 即可。

## 第二則完整劇情精華資料來源順位

第二則完整劇情精華只使用完整解說影片或完整單集簡介，不使用作品總介擴寫。

順位如下：

1. YouTube 完整解說影片
2. 官方網站單集簡介
3. Wikipedia episode list
4. Fandom episode guide
5. 若以上來源都未取得足夠完整的劇情資料，輸出：

```text
完整劇情精華：

目前沒有找到符合條件的完整劇情資訊。
```

AniList、TMDB、作品總介與 `basic_intro` 只用於第一則作品介紹，不用於產生第二則完整劇情精華。

## 測試

```powershell
uv run python -m unittest discover -s tests -p "test*.py"
```

目前測試重點包含搜尋別名、候選合併、季數判斷、YouTube 劇情摘要格式、Fandom 單集資料整理與 Gemini 錯誤訊息處理。

## 專案結構

```text
search.py                         主流程與核心搜尋/生成邏輯
answer_cache.py                   本機 SQLite 快取資料庫
search_flow_timed.py              完整流程計時版入口
episode_summary_finder.py         Fandom/Wikipedia 單集簡介抓取工具
test_youtube_transcript_timing.py YouTube 音訊轉逐字稿耗時測試
tests/                            單元測試
```

## 注意事項

- 請勿把 API key 寫進程式碼或提交到版本控制。
- `__pycache__`、`.env`、`.venv`、測試快取與 coverage 檔案已列入 `.gitignore`。
- YouTube 音訊流程會呼叫外部工具 `yt-dlp`，沒有安裝時會自動略過該候選影片。
