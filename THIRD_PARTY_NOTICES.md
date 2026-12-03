# 第三方元件聲明

本倉庫**不內含**下列第三方程式元件：「一鍵安裝」時會下載到 `runtime\`，執行檔安裝包則把它們編譯或附在安裝資料夾中。
各元件依其授權使用，著作權歸原作者所有。

一鍵安裝另外會下載：

| 元件 | 用途 | 授權 |
|---|---|---|
| [uv](https://github.com/astral-sh/uv) 0.5.11 | 下載 Python、建立執行環境、安裝套件 | MIT 或 Apache License 2.0 |
| [python-build-standalone](https://github.com/astral-sh/python-build-standalone) 的 Python 3.12 | 私有的 Python 執行環境（含 Tcl/Tk） | PSF License 2.0 等（見其發佈說明） |

執行檔（[Nuitka](https://nuitka.net/) 編譯）與一鍵安裝的執行環境都包含：

| 元件 | 用途 | 授權 |
|---|---|---|
| [Python](https://www.python.org/) 3.12 執行環境與標準函式庫 | 程式執行 | Python Software Foundation License 2.0 |
| [Tcl/Tk](https://www.tcl-lang.org/) 8.6 | 視窗、選單、控制面板 | Tcl/Tk License（BSD 類） |
| [Pillow](https://python-pillow.org/) 11 | 圖片解碼、繪圖 | MIT-CMU（HPND） |
| └ Pillow 內含的 libwebp 1.5、libjpeg-turbo、zlib-ng、FreeType 2.13、Little CMS 2.16、libtiff 4.6 | 圖片與字型處理 | 各為 BSD／IJG／zlib／FreeType（FTL）／MIT／libtiff 等寬鬆授權 |
| [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python) 0.1.7 | 動作名稱簡轉繁 | Apache License 2.0 |
| └ 內含的 [OpenCC](https://github.com/BYVoid/OpenCC) 詞典資料 | 簡繁轉換詞典 | Apache License 2.0 |
| [OpenSSL](https://www.openssl.org/) 3（libcrypto，Python 的雜湊模組附帶） | 錢包簽章用的雜湊 | Apache License 2.0 |
| [libffi](https://sourceware.org/libffi/) | Python ctypes | MIT |
| Microsoft Visual C++ 執行期（vcruntime140） | Python 執行環境 | Microsoft 可再散布元件授權 |
| Nuitka 執行期程式碼 | 編譯後的執行支援 | Apache License 2.0 |
| MinGW-w64 執行期函式庫（libgcc、winpthreads） | 編譯器執行期支援 | GCC Runtime Library Exception／MIT／ZPL |

各授權全文：

- PSF License 2.0：https://docs.python.org/3/license.html
- Tcl/Tk License：https://www.tcl-lang.org/software/tcltk/license.html
- Pillow（MIT-CMU）：https://github.com/python-pillow/Pillow/blob/main/LICENSE
- Apache License 2.0：https://www.apache.org/licenses/LICENSE-2.0
- GCC Runtime Library Exception：https://www.gnu.org/licenses/gcc-exception-3.1.html

DeskPet 使用 Windows 內建的 API（分層視窗、Media Foundation、DPAPI、系統匣），這些屬於作業系統的一部分，未隨本軟體散布。
執行檔安裝包**不包含**任何 GPL／LGPL 授權的元件。

建置用的 `tools/ChineseTraditional.isl`（Inno Setup 安裝程式的繁體中文介面文字）取自 [Inno Setup](https://github.com/jrsoftware/issrc) 原始碼倉庫的社群翻譯，依 Inno Setup 授權使用。
