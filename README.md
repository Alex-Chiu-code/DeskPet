# DeskPet 桌寵

住在 Windows 桌面上的 AI 娘桌寵。9 個角色、1040 個逐幀動畫動作，會走來走去、跳到視窗上、互相聊天、陪你讀書、提醒待辦，
還有掛機顯卡和小遊戲。以 [AIchanDesk](https://github.com/jyunnnnnn/AIchanDesk) 為藍本重寫，使用 [aboutme-pets](https://github.com/hunmer/aboutme-pets) 的動畫素材。

> **非官方同人作品。** 與 Anthropic、OpenAI、DeepSeek、Google、智譜、阿里巴巴、xAI、月之暗面、NVIDIA 均無關。
> 使用前請先閱讀 [免責聲明](DISCLAIMER.md)；素材與署名見 [引用與授權](ATTRIBUTION.md)。

## 安裝

兩種方式都**不需要**事先安裝 Python，也**不需要**系統管理員權限。需求：Windows 10 / 11（64 位元）。

### 方式一：安裝檔（推薦一般使用者）

1. 到 [Releases](../../releases/latest) 下載 `DeskPet-Setup-<版本>.exe`（約 2 GB，已內含角色素材與執行環境）。
2. 雙擊執行，照畫面按「下一步」。出現「Windows 已保護您的電腦」時，點「**其他資訊**」→「**仍要執行**」
   （程式沒有付費的程式碼簽章，不是病毒；可以用 Releases 頁面上的 SHA-256 核對檔案）。
3. 裝好會自動啟動；之後用開始功能表或桌面的「DeskPet 桌寵」開啟。要移除就到 Windows「設定 → 應用程式」。

### 方式二：原始碼＋一鍵安裝（想拿最新程式碼、或想自己改的人）

**需求**：網路（下載約 50 MB 的執行環境）、約 2.5 GB 磁碟空間（下載的 ZIP 另需 2 GB，裝好可刪）。

1. 下載本倉庫（約 2 GB，角色素材已內含）：右上角 **Code → Download ZIP** 後解壓縮（路徑可以有中文）；或 `git clone`。
2. 雙擊 **`一鍵安裝.bat`**。
3. 等它跑完（約 1～2 分鐘），會自動啟動，並在桌面與開始功能表建立「DeskPet 桌寵」捷徑。

一鍵安裝會做這些事，**全部裝在專案資料夾裡**，不動系統上原本的 Python：

| 步驟 | 內容 | 位置 |
|---|---|---|
| 1 | 下載 [uv](https://github.com/astral-sh/uv)（Python 管理工具，單一執行檔） | `runtime\uv\` |
| 2 | 用 uv 下載私有的 Python 3.12（含 tkinter）並建立虛擬環境 | `runtime\python\`、`runtime\venv\` |
| 3 | 安裝套件（Pillow、OpenCC） | `runtime\venv\` |
| 4 | 檢查角色素材（已內含；缺少時才從原作者 GitHub 下載） | `assets\aboutme-pets\` |
| 5 | 建立桌面與開始功能表捷徑 | — |

之後用桌面捷徑或 **`啟動 DeskPet.bat`** 開啟。要移除就雙擊 **`解除安裝.bat`**，再刪掉資料夾即可。

**進階選項**（在命令列執行）：

```bat
一鍵安裝.bat -NoShortcut -NoLaunch                     :: 不建捷徑、裝完不自動啟動
解除安裝.bat -All                                      :: 連設定、好感度與 token 錢包一起刪除
```


## 功能

- **9 個角色**：小克、大肥魚（兩套動作）、GPT、Gemini、千問、GLM、Grok、Kimi，最多同時 6 隻。
- **互動**：摸頭、拎起來甩、丟出去、空中接住、滾輪飛高高；丟到螢幕邊會貼邊探頭；會跳到開著的視窗上，視窗移動會跟著走。
- **說話泡泡**：每個角色有自己風格的泡泡，依動作與狀態說話；角色之間會聊天、抱抱、撞飛。
- **餵食**：每種食物都有對應的吃東西動畫，只會出現該角色有動畫的品項。
- **生活**：待辦提醒、陪讀 25 分鐘、整點報時、好感度 10 級。
- **掛機顯卡**：開著程式就會累積 token，可以超頻、換新顯卡（25 張虛構顯卡）。
- **小遊戲**：猜拳、猜糖果、比大小、骰寶、高低牌、寵物賽跑，選項直接浮在角色旁邊點（點旁邊取消），可以用虛擬 token 下注，單局上限 100 BB。猜拳、猜糖果、比大小贏家抽水 5%；骰寶、高低牌、賽跑的賠率本身就含莊家優勢，不另外抽水。賽跑可以按「跳過」直接看結果。
- **語言**：繁體中文／简体中文，在控制面板「設定」切換（簡體由 OpenCC 自動轉換，含大陸用語）。
- **不影響玩遊戲**：偵測到全螢幕程式就全部藏起來、停止動畫與音效；行程優先順序為「低於標準」；支援雙螢幕。
- **流暢度可調**：設定裡可選拖曳、丟擲、掉落的更新率 30／60／90 FPS（物理以連續時間計算，只在動作那一兩秒提高計時精度）。
- **小陽台**：可放在螢幕任何地方、拖曳移動、拉兩端調整寬度；角色放進去就只在裡面原地活動。

操作：在角色身上按**右鍵**開選單；點**系統匣圖示兩下**開控制面板；`Ctrl+Alt+P` 一鍵藏起來。
完整的使用說明見 [使用說明.md](使用說明.md)。

## 開發

```bat
:: 用一鍵安裝準備好的環境
runtime\venv\Scripts\python.exe main.py

:: 或用你自己的 Python 3.10+（需要 tkinter）
pip install -r requirements.txt
python main.py
```

| 指令 | 用途 |
|---|---|
| `python tools\check_packs.py` | 檢查每個角色包的動作對應（點擊、走路、睡覺……） |
| `python tools\import_lines.py <AIchanDesk 路徑>` | 從 AIchanDesk 匯入台詞 |
| `python tools\build_release.py` | 建置執行檔安裝程式（需要 Nuitka 與 Inno Setup 6，見檔案開頭說明） |

### 專案結構

```
main.py                 入口（DPI、單一執行個體、低優先順序）
deskpet/
  world.py              主迴圈、多螢幕、全螢幕偵測、熱鍵、聊天、食物、待辦、陪讀
  pet.py                一隻桌寵：動畫時鐘、狀態機、物理、互動、泡泡、音效
  roles.py              邏輯角色（click_head、sleep…）→ 動作 id 的對應
  assets/               角色包解析、精靈圖切幀裁邊縮放、LRU 快取與背景載入
  platforms.py          視窗頂端當平台
  items.py              食物與對應的吃東西動畫
  love.py / todo.py     好感度、待辦提醒
  games.py              小遊戲（桌面選項、下注）
  economy.py            token、掛機顯卡曲線、加密錢包
  advice.py             依大小與記憶體建議同時開幾隻
  render.py             說話泡泡（各角色風格）
  win32.py              分層視窗、多螢幕、DPI、MFPlay 音效
  ui/                   右鍵選單、控制面板、系統匣、選項泡泡、顯卡圖
data/                   角色台詞、對話（CC BY-NC-SA 4.0）
fonts/                  jf open 粉圓（OFL）
assets/                 角色動畫素材（aboutme-pets，CC BY-NC-SA 4.0）、捷徑圖示
scripts/                一鍵安裝、解除安裝、素材檢查
tools/                  檢查、匯入、建置工具
licenses/               上游授權全文
```

設定存在 `%APPDATA%\DeskPet\settings.json`，token 錢包在 `%APPDATA%\DeskPet\wallet.dat`，動畫快取與錯誤紀錄在 `%LOCALAPPDATA%\DeskPet\`。

### 關於 token 錢包

錢包以 Windows DPAPI 加密並加上 HMAC 簽章，用來避免檔案被直接手改。因為原始碼公開，簽章金鑰也是公開的，
這個保護只防得了直接修改檔案，防不了自己寫程式改；它只是單機遊戲的虛擬點數，沒有任何現實價值。

## 授權

| 內容 | 授權 |
|---|---|
| 原始碼（`main.py`、`deskpet/`、`scripts/`、`tools/` 中的 `.py`、`.ps1`、`.bat`） | [MIT](LICENSE) |
| 角色台詞與對話（`data/`） | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hant)（禁止商用） |
| 角色動畫素材（`assets/aboutme-pets/`，取自 hunmer/aboutme-pets） | CC BY-NC-SA 4.0；`dsh` 另受上游禁止商用限制 |
| 字型 jf open 粉圓（`fonts/`） | SIL Open Font License 1.1 |
| 第三方元件 | 見 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) |

注意：程式碼雖然是 MIT，但**搭配的素材與台詞禁止商用**；任何人散布包含素材的版本，都必須遵守 CC BY-NC-SA 4.0。
完整署名見 [ATTRIBUTION.md](ATTRIBUTION.md)；引用本專案請見 [CITATION.cff](CITATION.cff)。
