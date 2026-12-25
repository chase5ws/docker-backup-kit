# docker-backup-kit · ver 13

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/logo-dark.png"><img src="assets/brand/logo.png" width="128" alt="docker-backup-kit logo"></picture></p>

把 Docker Compose 服務用 age 加密備份到私人 Git repo，新電腦一個指令還原 · Encrypted backups of Docker Compose services to a private Git repository, restored on a new machine with one command

[![CI](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml/badge.svg)](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml) ![Bash](https://img.shields.io/badge/Bash-script-4EAA25?logo=gnubash&logoColor=white) ![Platform](https://img.shields.io/badge/platform-Docker-555555) ![License](https://img.shields.io/badge/license-MIT-blue)

技術簡報（完整技術圖）/ Tech slides (full diagrams): https://chase5ws.com/os/slides/docker-backup-kit/ · 技術文件 / Technical reference: [docs/TECHNICAL.md](docs/TECHNICAL.md) · 作者網站 / Author: https://chase5ws.com · 繁體中文 / Chinese only: [README.zh-TW.md](README.zh-TW.md)

## 1. 這是什麼 / What it is

自己架在一台電腦上的 Docker Compose 服務，真正難重建的是 volume 裡的資料、compose 設定和散落各處的腳本；資料庫和設定一旦跟著硬碟壞掉就沒了。現成的備份方案多半要另一台伺服器、雲端儲存帳號，或要停掉服務才能複製。

On a self-hosted Docker Compose machine, what is hard to rebuild is the data in volumes, the compose files and the scripts around them; databases and settings die with the disk. Most backup tools need another server, a cloud storage account, or a stopped service to copy safely.

docker-backup-kit 是一支 Bash 腳本加一個不連網的輔助容器：把 compose 設定和每個 volume 打包、壓縮、用 [age](https://age-encryption.org) 加密，推到你自己的**私人** Git repo（稱為 vault）。在新電腦只要 clone vault、執行 `bash docker-backup restore`、輸入備份密碼就能還原。

docker-backup-kit is one Bash script plus a helper container with no network: it packs the compose settings and each volume, compresses them, encrypts with [age](https://age-encryption.org), and pushes the result to your own **private** Git repository (the vault). On a new machine you clone the vault, run `bash docker-backup restore`, and type the backup password.

<p align="center"><img src="docs/promo.png" width="640" alt="docker-backup-kit promo: clone the vault, run bash docker-backup restore"></p>

## 2. 功能 / Features

| 功能 / Feature | 怎麼用 / How |
|---|---|
| 一次設定 / One-time setup | `docker-backup init <project>`：從執行中的容器找出 compose 檔、volume、`.env`，寫成設定檔 / Reads the running containers and writes the config |
| 備份密碼 / Backup password | `docker-backup password`：至少 12 個字、輸入兩次；之後排程備份不必再輸入 / 12+ characters, typed twice; scheduled backups never ask for it |
| 備份 / Backup | `docker-backup backup`：服務不停機（SQLite 用 backup API），沒變就不上傳 / Services keep running (SQLite via its backup API); unchanged items are skipped |
| 演練 / Drill | `docker-backup drill`：解開每項最新備份並核對 SHA-256 與 SQLite 完整性 / Opens every latest copy and verifies checksums and SQLite integrity |
| 還原 / Restore | `bash docker-backup restore`：建立 volume、放回設定、clone 程式碼，印出啟動指令；絕不覆蓋既有資料 / Creates volumes, restores settings, clones sources and prints the start command; never overwrites |
| 並行還原測試 / Side-by-side restore | `restore --prefix <前綴>`：volume 還原成加上前綴的新名字 / Restores volumes under new prefixed names |
| 排程 / Schedule | `docker-backup schedule on`：macOS 每小時；Linux 印出 cron 行 / Hourly on macOS; prints a cron line on Linux |
| 金鑰檔 / Secret files | `docker-backup secrets on`：把 `.env` 等也加密放進 vault（預設只列出名稱） / Seals `.env` and similar files into the vault (listed only by default) |
| 狀態 / Status | `docker-backup status --json`：每項最後備份時間、大小、份數與錯誤 / Last copy, size, count and error per item |

## 3. 快速啟動 / Quick Start

需要 macOS 或 Linux，加上 Docker、Git、Bash；其他工具都在輔助容器裡。先在 GitHub 建一個空的**私人** repo 當 vault。 / Needs macOS or Linux with Docker, Git and Bash; everything else runs in the helper container. First create an empty **private** GitHub repository to be the vault.

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose project>   # 寫入 ~/.docker-backup/config / writes the config
# 編輯 config：把 vault 改成你的私人 repo / edit the config: set vault to your private repository
./docker-backup password                 # 至少 12 個字，輸入兩次 / 12+ characters, twice
./docker-backup backup
./docker-backup drill                    # 確認備份打得開 / prove it opens
./docker-backup schedule on              # macOS 每小時；Linux 印出 cron 行 / hourly on macOS; cron line on Linux
```

在新電腦還原 / Restore on a new machine:

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore               # 只會問備份密碼 / asks only for the password
```

先停掉舊電腦上的同一組服務，再執行印出來的 `docker compose … up -d --build`，或加 `--start`。 / Stop the same services on the old machine first, then run the printed `docker compose … up -d --build`, or pass `--start`.

| 訊息 / Message | 處理 / Fix |
|---|---|
| `Encryption is not set up` | 先執行 `docker-backup password` / Run `password` first |
| `Could not confirm that <owner/repo> is private` | vault 是公開的，或無法確認為私人 / The vault is public, or privacy could not be confirmed |
| `The vault is encrypted with a different password` | 先 `restore`，或換一個空 repo / Restore first, or use an empty repository |
| `… data files cannot be copied safely while running` | PostgreSQL、MySQL/MariaDB、MongoDB 請先 dump 到 volume / Dump the database into a volume first |
| `larger than GitHub's 100 MB file limit` | 用 `exclude` 排除快取等 / Exclude caches with `exclude` |

開發 / Development:

```bash
bash test/run.sh    # 22 項端對端檢查，需要執行中的 Docker 與 python3 / 22 end-to-end checks; needs a running Docker and python3
```

環境變數都是選用的 / All environment variables are optional: `DOCKER_BACKUP_HOME`（設定與狀態資料夾 / config and state folder）、`DOCKER_BACKUP_LANG`（`zh*` 顯示中文 / Chinese output）、`DOCKER_BACKUP_LABEL`（launchd 標籤 / launchd label）、`DOCKER_BACKUP_PASSWORD_FILE`（測試用 / for tests）。

## 4. 系統架構 / Architecture

```mermaid
flowchart LR
    SCH["排程或使用者<br/>Schedule or user"] --> CLI["docker-backup<br/>Bash CLI"]
    VOL[("Docker volume 與 compose 設定<br/>Volumes and compose files")] -->|"唯讀<br/>read-only"| HELP["輔助容器，不連網<br/>Helper container, no network"]
    CLI -->|"docker run"| HELP
    HELP -->|"age 加密檔<br/>encrypted .age"| CLI
    CLI -->|"git push"| VAULT[("私人 Git repo：vault<br/>Private Git repo: vault")]
    VAULT -->|"git clone + restore"| NEW["新電腦<br/>New machine"]
```

| 元件 / Component | 職責 / Responsibility |
|---|---|
| `docker-backup` | 所有指令、設定、vault 的 git 操作、保留策略、還原與排程 / All commands, config, vault git, retention, restore and scheduling |
| `helper/` | 輔助容器：打包、zstd 壓縮、age 加密、解包與驗證 / Helper container: pack, zstd, age, unpack and verify |
| `~/.docker-backup/` | 設定、公鑰、鎖住的金鑰、狀態 / Config, public key, locked key, state |
| vault | 加密備份、`key.age` 與程式副本，所以能獨立還原 / Encrypted backups, `key.age` and a copy of the program, so it restores on its own |

完整元件圖、備份與還原循序圖、CI 流程在[技術簡報](https://chase5ws.com/os/slides/docker-backup-kit/)；設定檔、檔案格式與測試細節在[技術文件](docs/TECHNICAL.md)。 / The full component diagram, the backup and restore sequences and the CI flow are in the [tech slides](https://chase5ws.com/os/slides/docker-backup-kit/); the config, file formats and test details are in the [technical reference](docs/TECHNICAL.md).

## 5. 安全與限制 / Security & Limitations

- **忘記密碼就無法還原。** 密碼不存在任何地方；拿到 vault 的人可以離線猜密碼，請用長、沒在別處用過的密碼。 / **Forget the password and the backups are gone.** It is stored nowhere; anyone with a copy of the vault can guess offline, so use a long, unique password.
- 沒設定密碼前不會備份、不會上傳、也不能開排程；GitHub vault 必須能確認為私人，compose 設定裡有像金鑰的內容就拒絕（非 GitHub 遠端不做私人檢查）。 / Until a password is set nothing is backed up, uploaded or scheduled; a GitHub vault must be confirmed private and key-like content in the settings is refused (non-GitHub remotes are not checked).
- 輔助容器不連網、權限最小，volume 唯讀掛載。 / The helper container has no network and minimal capabilities; volumes are mounted read-only.
- 不備份 bind mount；拒絕 PostgreSQL、MySQL/MariaDB、MongoDB 原始資料檔；單一備份檔上限 99 MB；每個檔案各自一致，但一組檔案不保證是同一瞬間。 / Bind mounts are not backed up; raw database server files are refused; 99 MB per archive; each file is consistent, but files changed together may not be from the same instant.
- vault 只留一個 commit 並強制推送，請用專門的 repo；能寫入 vault 的人可以換掉備份，只從自己掌控的 repo 還原。 / The vault keeps one commit and is force-pushed, so use a dedicated repository; anyone who can write to it can replace a backup, so restore only from a repository you control.

完整清單見[技術文件第 11 節](docs/TECHNICAL.md)。 / Full list in [section 11 of the technical reference](docs/TECHNICAL.md).

## 6. 決策樹 / Decision Tree

只收錄有留下原因的決策；每做一個決策就在這棵樹加一個節點：實線是採用的做法，虛線是放棄的做法。 / Only decisions with a recorded reason are listed. Every decision adds a node here: solid lines are what was chosen, dashed lines what was dropped.

```mermaid
flowchart TD
    G(["目標：硬碟壞了也能重建 Docker 服務<br/>Goal: rebuild Docker services after a dead disk"]) --> D1{{"備份放哪裡？<br/>Where do backups go?"}}
    D1 -->|"採用 chosen"| A1["age 加密後推到私人 Git repo<br/>age-encrypted, pushed to a private Git repo"]
    D1 -.->|"不需要 not needed"| X1["另一台伺服器或雲端儲存帳號<br/>Another server or a storage account"]
    A1 --> D6{{"2026-12-24 還原的檔案歸誰？<br/>Who owns restored files?"}}
    D6 -->|"採用 chosen"| A6["0.2.1：目前使用者<br/>0.2.1: the current user"]
    D6 -.->|"修正 fixed"| X6["0.2.0：在 Linux 上屬於 root<br/>0.2.0: root on Linux"]
```

| 日期 / Date | 決策 / Decision | 原因 / Why |
|---|---|---|
| 起始 / Start | 加密後放進私人 Git repo（`830b025`） / Encrypted into a private Git repo | 不需另外的伺服器或雲端帳號 / No extra server or storage account |
| 2026-12-24 | 0.2.1：還原的設定與金鑰檔改為目前使用者所有（`c024127`） / 0.2.1: restored settings and secrets belong to the user | 在 Linux 上它們原本屬於 root / On Linux they belonged to root |

## 7. 作者與授權 / Author & License

<p align="center"><a href="https://chase5ws.com"><img src="https://chase5ws.com/assets/brand/author-card.png" width="640" alt="Chase Tseng, Product-minded Software Engineer. Website chase5ws.com, email support@chase5ws.com, LinkedIn linkedin.com/in/chase5ws, GitHub github.com/chase5ws"></a></p>

<p align="center"><sub>授權 / License: MIT（<a href="LICENSE">LICENSE</a>） · 標題的 ver N = 人為 commit 數 / ver N in the title counts human commits</sub></p>
