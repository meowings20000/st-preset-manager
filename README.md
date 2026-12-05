# SillyTavern 預設管理器

本機小工具：查看、封存、**刪除**、還原 SillyTavern 的 **OpenAI Settings** 預設。  
刪除不可復原。封存是搬到隔壁資料夾，可以還原。用來把 `/api/settings/get` 變小，手機開頁比較不卡。

## 做什麼

- 列出 `data/default-user/OpenAI Settings/` 裡每個 `.json`：大小、修改時間
- 標出目前使用中的預設（讀 `settings.json`，不會改它）
- **封存**：搬到隔壁的 `OpenAI Settings-archive/`（可還原）
- **刪除**：直接刪檔，會再確認一次
- **還原**：從 archive 搬回去
- 使用中的預設不能封存、不能刪

封存後要 **重啟 SillyTavern**，再開頁才會少載那些預設。

## 怎麼開

需要 Python 3.8+（只要標準庫）。

```bash
python preset_manager.py
```

瀏覽器開 http://127.0.0.1:8765  
只綁本機，不會對外。

預設根目錄是 `C:\bed\SillyTavern`。別的路徑：

```bash
python preset_manager.py --root "D:\path\to\SillyTavern"
```

或環境變數 `ST_ROOT`。

## 注意

- 先停／重啟酒館再期望列表生效；執行中的 ST 記憶體裡還是舊清單。
- 不要把 `settings.json` 或 API key 放進這個 repo。
