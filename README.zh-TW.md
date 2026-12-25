# docker-backup-kit

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/logo-dark.png"><img src="assets/brand/logo.png" width="128" alt="docker-backup-kit logo"></picture></p>

把 Docker Compose 服務用 age 加密備份到私人 Git repo，新電腦一個指令還原。

[![test](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml/badge.svg)](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml) ![Bash](https://img.shields.io/badge/Bash-script-4EAA25?logo=gnubash&logoColor=white) ![Python](https://img.shields.io/badge/Python-helper-3776AB?logo=python&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![age](https://img.shields.io/badge/encryption-age-555555) ![version](https://img.shields.io/badge/version-0.2.1-informational) ![License](https://img.shields.io/badge/license-MIT-blue)

技術簡報（完整技術圖）：https://chase5ws.com/os/slides/docker-backup-kit/ · 技術文件：[docs/TECHNICAL.md](docs/TECHNICAL.md) · 作者網站：https://chase5ws.com · [中英對照 / Bilingual README](README.md)

## 1. 這是什麼

自己架在一台電腦上的 Docker Compose 服務，真正難重建的是 volume 裡的資料、compose 設定和散落各處的腳本；資料庫和設定一旦跟著硬碟壞掉就沒了。現成的備份方案多半要另一台伺服器、雲端儲存帳號，或要停掉服務才能複製。

docker-backup-kit 是一支 Bash 腳本加一個不連網的輔助容器：把 compose 設定和每個 volume 打包、壓縮、用 [age](https://age-encryption.org) 加密，推到你自己的**私人** Git repo（稱為 vault）。在新電腦只要 clone vault、執行 `bash docker-backup restore`、輸入備份密碼就能還原。

<p align="center"><img src="docs/promo.png" width="640" alt="docker-backup-kit promo: clone the vault, run bash docker-backup restore"></p>

## 2. 功能

| 功能 | 怎麼用 |
|---|---|
| 一次設定 | `docker-backup init <專案>`：從執行中的容器找出 compose 檔、volume、`.env`，寫成設定檔 |
| 備份密碼 | `docker-backup password`：至少 12 個字、輸入兩次；之後排程備份不必再輸入 |
| 備份 | `docker-backup backup`：服務不停機（SQLite 用 backup API），沒變就不上傳 |
| 演練 | `docker-backup drill`：解開每項最新備份並核對 SHA-256 與 SQLite 完整性 |
| 還原 | `bash docker-backup restore`：建立 volume、放回設定、clone 程式碼，印出啟動指令；絕不覆蓋既有資料 |
| 並行還原測試 | `restore --prefix <前綴>`：volume 還原成加上前綴的新名字 |
| 排程 | `docker-backup schedule on`：macOS 每小時；Linux 印出 cron 行 |
| 金鑰檔 | `docker-backup secrets on`：把 `.env` 等也加密放進 vault（預設只列出名稱） |
| 狀態 | `docker-backup status --json`：每項最後備份時間、大小、份數與錯誤 |

## 3. 快速啟動

需要 macOS 或 Linux，加上 Docker、Git、Bash；其他工具都在輔助容器裡。先在 GitHub 建一個空的**私人** repo 當 vault。

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose 專案名稱>   # 產生 ~/.docker-backup/config，名稱看 docker compose ls
# 編輯 config，把 vault 改成你的私人 repo
./docker-backup password                 # 至少 12 個字，輸入兩次
./docker-backup backup
./docker-backup drill                    # 確認備份打得開
./docker-backup schedule on              # macOS 每小時一次；Linux 會印出 cron 設定
```

在新電腦還原：

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore               # 只會問備份密碼
```

先停掉舊電腦上的同一組服務，再執行印出來的 `docker compose … up -d --build`，或加 `--start`。

| 訊息 | 處理 |
|---|---|
| `Encryption is not set up` | 先執行 `docker-backup password` |
| `Could not confirm that <owner/repo> is private` | vault 是公開的，或無法確認為私人 |
| `The vault is encrypted with a different password` | 先 `restore`，或換一個空 repo |
| `… data files cannot be copied safely while running` | PostgreSQL、MySQL/MariaDB、MongoDB 請先 dump 到 volume |
| `larger than GitHub's 100 MB file limit` | 用 `exclude` 排除快取等 |

開發：

```bash
bash test/run.sh    # 22 項端對端檢查，需要執行中的 Docker 與 python3
```

環境變數都是選用的：`DOCKER_BACKUP_HOME`（設定與狀態資料夾）、`DOCKER_BACKUP_LANG`（`zh*` 顯示中文）、`DOCKER_BACKUP_LABEL`（launchd 標籤）、`DOCKER_BACKUP_PASSWORD_FILE`（測試用）。

## 4. 系統架構

```mermaid
flowchart LR
    SCH["排程或使用者"] --> CLI["docker-backup<br/>Bash CLI"]
    VOL[("Docker volume 與 compose 設定")] -->|"唯讀"| HELP["輔助容器，不連網"]
    CLI -->|"docker run"| HELP
    HELP -->|"age 加密檔"| CLI
    CLI -->|"git push"| VAULT[("私人 Git repo：vault")]
    VAULT -->|"git clone + restore"| NEW["新電腦"]
```

| 元件 | 職責 |
|---|---|
| `docker-backup` | 所有指令、設定、vault 的 git 操作、保留策略、還原與排程 |
| `helper/` | 輔助容器：打包、zstd 壓縮、age 加密、解包與驗證 |
| `~/.docker-backup/` | 設定、公鑰、鎖住的金鑰、狀態 |
| vault | 加密備份、`key.age` 與程式副本，所以能獨立還原 |

完整元件圖、備份與還原循序圖、CI 流程在[技術簡報](https://chase5ws.com/os/slides/docker-backup-kit/)；設定檔、檔案格式與測試細節在[技術文件](docs/TECHNICAL.md)。

## 5. 安全與限制

- **忘記密碼就無法還原。** 密碼不存在任何地方；拿到 vault 的人可以離線猜密碼，請用長、沒在別處用過的密碼。
- 沒設定密碼前不會備份、不會上傳、也不能開排程；GitHub vault 必須能確認為私人，compose 設定裡有像金鑰的內容就拒絕（非 GitHub 遠端不做私人檢查）。
- 輔助容器不連網、權限最小，volume 唯讀掛載。
- 不備份 bind mount；拒絕 PostgreSQL、MySQL/MariaDB、MongoDB 原始資料檔；單一備份檔上限 99 MB；每個檔案各自一致，但一組檔案不保證是同一瞬間。
- vault 只留一個 commit 並強制推送，請用專門的 repo；能寫入 vault 的人可以換掉備份，只從自己掌控的 repo 還原。

完整清單見[技術文件第 11 節](docs/TECHNICAL.md)。

## 6. 決策樹

每做一個決策就在這棵樹加一個節點：實線是採用的做法，虛線是放棄的做法。

```mermaid
flowchart TD
    G(["目標：硬碟壞了也能重建 Docker 服務"]) --> D1{{"備份放哪裡？"}}
    D1 -->|"採用"| A1["age 加密後推到私人 Git repo"]
    D1 -.->|"不需要"| X1["另一台伺服器或雲端儲存帳號"]
    A1 --> D2{{"2026-12-24 叫什麼名字？"}}
    D2 -->|"採用"| A2["docker-backup-kit"]
    D2 -.->|"改掉"| X2["dockark"]
    A2 --> D3{{"2026-12-24 金鑰怎麼保管？"}}
    D3 -->|"採用"| A3["輸入兩次的密碼鎖住 key.age"]
    D3 -.->|"放棄"| X3["產生的復原金鑰"]
    A3 --> D4{{"2026-12-24 vault 怎麼獨立還原？"}}
    D4 -->|"採用"| A4["vault 帶著相同的程式，有測試"]
    A4 --> D5{{"2026-12-24 沒加密能排程嗎？"}}
    D5 -->|"採用"| A5["macOS 與 Linux 都拒絕"]
    A5 --> D6{{"2026-12-24 還原的檔案歸誰？"}}
    D6 -->|"採用"| A6["0.2.1：目前使用者"]
    D6 -.->|"修正"| X6["0.2.0：在 Linux 上屬於 root"]
```

| 日期 | 決策 | 原因 |
|---|---|---|
| 起始 | 加密後放進私人 Git repo（`830b025`） | 不需另外的伺服器或雲端帳號 |
| 2026-12-24 | 從 `dockark` 改名為 docker-backup-kit（`b017d94`） | Commit 只記錄改動 |
| 2026-12-24 | 改用自己輸入兩次的密碼，取代產生的復原金鑰（`4f5b631`） | Commit 只記錄改動 |
| 2026-12-24 | 測試 vault 帶著與本 repo 相同的程式（`c92afe0`） | Commit 只記錄改動 |
| 2026-12-24 | Linux 上沒有加密也拒絕排程（`92ed7af`） | Commit 只記錄改動 |
| 2026-12-24 | 0.2.1：還原的設定與金鑰檔改為目前使用者所有（`c024127`） | 在 Linux 上它們原本屬於 root |

## 7. 作者與授權

<p align="center"><a href="https://chase5ws.com"><img src="https://chase5ws.com/assets/brand/author-card.png" width="640" alt="Chase Tseng, Product-minded Software Engineer. Website chase5ws.com, email support@chase5ws.com, LinkedIn linkedin.com/in/chase5ws, GitHub github.com/chase5ws"></a></p>

<p align="center"><sub>授權：MIT（<a href="LICENSE">LICENSE</a>）</sub></p>
