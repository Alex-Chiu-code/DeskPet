# 引用與授權（署名）

DeskPet 使用了以下創作者的作品。依 CC BY-NC-SA 4.0 的要求，在此標示作者、來源、授權與修改內容。
謝謝所有原作者。

## 角色動畫素材

| 項目 | 作者／來源 | 授權 |
|---|---|---|
| 9 個角色動作包、1040 個逐幀動畫、動作音效（安裝資料夾 `pets\`） | [hunmer/aboutme-pets](https://github.com/hunmer/aboutme-pets) | CC BY-NC-SA 4.0 |
| 其中 `pets\dsh`（藍毛小女僕） | 上游 [PC2005-cloud/dsh-pet](https://github.com/PC2005-cloud/dsh-pet)，經 aboutme-pets 轉換 | 素材禁止商用；公開二創須署名上游倉庫 |
| 基礎立繪形象 | [lokicorvus/crosspet](https://github.com/lokicorvus/crosspet)（CrossPet · 跨 AI 桌寵） | CC BY-NC-SA 4.0 |

CrossPet 立繪的角色設定來源（依 CrossPet 與 AIchanDesk 的標示）：

| 角色 | 設定來源 |
|---|---|
| 大肥魚（DeepSeek） | 原型「溟月」：上善無形；深藍女僕鯨魚娘：B 站 ZipZipPipe |
| GPT（白龍） | 「御姐白龍」：B 站 ZipZipPipe |
| GLM | B 站 ZipZipPipe；性格與專屬動作為 CrossPet 二創 |
| 千問 | B 站 ZipZipPipe；性格與專屬動作為 CrossPet 二創 |
| Gemini、Claude（小克） | 社群流行的 AI 娘設定（參考 ai-school-op、openpet-ai-girls） |
| Grok、Kimi | aboutme-pets 依 CrossPet 形象生成（金髮小魔女、星芒小女僕） |

**取得方式**：素材取自原作者 GitHub 的固定版本（commit `df864c0`，2026-11-19），**原樣**放在本倉庫的 `assets/aboutme-pets/`，
只保留程式用到的檔案（動畫精靈圖、頭像、音效、manifest、授權說明），並附上原倉庫的 README（含其授權說明）。

**修改說明**：DeskPet **未修改**素材原始檔案。執行時會在記憶體中裁切透明邊、縮放後顯示，
並把處理後的結果暫存在 `%LOCALAPPDATA%\DeskPet\cache`。動作名稱在畫面上以 OpenCC 轉為繁體顯示。

## 台詞與角色對話

| 項目 | 作者／來源 | 授權 |
|---|---|---|
| 小克、大肥魚、GPT、Gemini、千問、GLM 的台詞與角色間對話（`data\`） | [jyunnnnnn/AIchanDesk](https://github.com/jyunnnnnn/AIchanDesk) `characters/`，以 CrossPet 原文為基礎改寫 | CC BY-NC-SA 4.0 |
| Grok、Kimi 台詞，動作分類通用台詞，小遊戲台詞 | DeskPet 原創 | CC BY-NC-SA 4.0 |

**修改說明**：節錄 AIchanDesk 的台詞與對話，把對話中的姿態名稱對應到本軟體的動作分類；大肥魚的兩套動作包共用同一份台詞。

## 程式設計參考

| 項目 | 作者／來源 | 授權 |
|---|---|---|
| 分層透明視窗、MFPlay 音效播放、說話泡泡樣式、節日與時段判斷、待辦時間解析 | [jyunnnnnn/AIchanDesk](https://github.com/jyunnnnnn/AIchanDesk)（部分程式碼移植、改寫，見 `deskpet/win32.py`、`render.py`、`lines.py`、`todo.py`） | MIT（授權全文：`licenses/AIchanDesk-LICENSE.txt`） |
| 互動設計（甩動、貼邊、依時段打招呼等） | AIchanDesk、CrossPet 的設計概念 | — |

## 字型與圖示

| 項目 | 作者／來源 | 授權 |
|---|---|---|
| jf open 粉圓 2.1（泡泡與介面文字） | [justfont](https://github.com/justfont/open-huninn-font) | SIL Open Font License 1.1 |
| 食物、手勢等彩色圖示 | 執行時以 Windows 內建的 Segoe UI Emoji 字型繪製，**未隨本軟體散布** | 依 Windows 授權 |
| 掛機顯卡外觀 | DeskPet 以程式繪製的示意圖，未使用任何官方圖片或標誌 | — |

## 商標

角色名稱為各權利人的商標，本軟體僅作指示性使用；掛機顯卡為虛構的戲仿名稱。見 [免責聲明](DISCLAIMER.md) 第 2 點。

---

## 如何引用 DeskPet

如果你在文章、報告、影片或其他專案中提到或使用 DeskPet，建議這樣標示：

> DeskPet 桌寵（版本 0.5.6），https://github.com/Alex-Chiu-code/DeskPet。
> 角色素材：hunmer/aboutme-pets、lokicorvus/crosspet（CC BY-NC-SA 4.0）。

GitHub 頁面右側的「Cite this repository」會依 [CITATION.cff](CITATION.cff) 自動產生 APA／BibTeX 格式。

**轉載或改作素材時**，請直接依上表向**原作者**署名，並遵守 CC BY-NC-SA 4.0（禁止商用、相同方式分享），
不要只標示 DeskPet。
