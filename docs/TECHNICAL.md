# docker-backup-kit 技術文件 / Technical Reference

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/brand/logo-dark.png"><img src="../assets/brand/logo.png" width="128" alt="docker-backup-kit logo"></picture></p>

把 Docker Compose 服務用 age 加密備份到私人 Git repo，新電腦一個指令還原 · Encrypted backups of Docker Compose services to a private Git repository, restored on a new machine with one command

[![test](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml/badge.svg)](https://github.com/chase5ws/docker-backup-kit/actions/workflows/test.yml) ![Bash](https://img.shields.io/badge/Bash-script-4EAA25?logo=gnubash&logoColor=white) ![Python](https://img.shields.io/badge/Python-helper-3776AB?logo=python&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![age](https://img.shields.io/badge/encryption-age-555555) ![version](https://img.shields.io/badge/version-0.2.1-informational) ![License](https://img.shields.io/badge/license-MIT-blue)

介紹簡報 / Slides: https://chase5ws.com/os/slides/docker-backup-kit/ · 作者網站 / Author: https://chase5ws.com

[繁體中文說明](TECHNICAL.zh-TW.md)

> 這是完整技術文件；使用說明看 [README](../README.md)，技術圖的簡報版在 https://chase5ws.com/os/slides/docker-backup-kit/ 。 / Full technical reference. For usage see the [README](../README.md); the diagrams are also in the slides.

## 1. 概覽 / Overview

自己架在一台電腦上的 Docker Compose 服務，真正難重建的是 volume 裡的資料、compose 設定和散落各處的腳本；映像可以重新建置，程式碼在別的 repo，但資料庫和設定一旦跟著硬碟壞掉就沒了。現成的備份方案多半要另一台伺服器、雲端儲存帳號，或要停掉服務才能複製。

On a self-hosted Docker Compose machine, what is hard to rebuild is the data in volumes, the compose files and the scripts around them. Images can be rebuilt and source lives in other repositories, but databases and settings die with the disk. Most backup tools need another server, a cloud storage account, or a stopped service to copy safely.

docker-backup-kit 是一支 Bash 腳本（`docker-backup`）加一個不連網的輔助容器（`helper/`）。它把 compose 設定和每個 volume 打包、用 zstd 壓縮、用 [age](https://age-encryption.org) 加密，推到你自己的**私人** Git repo（稱為 vault）。vault 裡同時放著程式本身和用密碼鎖住的金鑰 `key.age`，所以在新電腦只要 clone vault、執行 `bash docker-backup restore`、輸入備份密碼就能還原。

docker-backup-kit is one Bash script (`docker-backup`) plus a helper container with no network (`helper/`). It packs the compose settings and each volume, compresses with zstd, encrypts with [age](https://age-encryption.org), and pushes the result to your own **private** Git repository (the vault). The vault also carries the program itself and `key.age`, the encryption key locked by your password, so on a new machine you clone the vault, run `bash docker-backup restore`, and type the backup password.

可以想成整台 Docker 主機的 SQL dump：compose 是資料表結構，volume 是資料。專案開始於 2026-12-24，目前版本 0.2.1。 / Think of it as a SQL dump for a whole Docker host: compose files are the schema, volumes are the rows. Started 2026-12-24; current version 0.2.1.

| 重建需要的東西 / Needed to rebuild | 放在哪裡 / Where it goes |
|---|---|
| compose、Dockerfile、腳本 / Compose files, Dockerfiles, scripts | 加密後放進 vault / encrypted in the vault |
| volume 資料 / Volume data | 加密後放進 vault / encrypted in the vault |
| 程式碼 / Source code | 從各自的 repo 重新 clone / cloned again from its own repository |
| 映像 / Images | 重新建置或下載，不存 / rebuilt or pulled again, not stored |
| 金鑰檔 / Secret files | 預設只列出名稱；打開 `secrets on` 才加密備份 / listed only by default; encrypted into the vault after `secrets on` |

<p align="center"><img src="promo.png" width="640" alt="docker-backup-kit promo: clone the vault, run bash docker-backup restore"></p>

## 2. 功能 / Features

- **一次設定 / One-time setup** — `init <compose 專案>` 從執行中容器的 compose 標籤找出 compose 檔、volume、`.env`，寫成 `~/.docker-backup/config`；bind mount 以註解列出 / `init <project>` reads the compose labels of running containers and writes the config, listing bind mounts as comments.
- **密碼鎖住金鑰 / Password-locked key** — `password` 要求至少 12 個字、輸入兩次；產生隨機 age 金鑰，用密碼加密成 `key.age`，本機只留公鑰 `recipient`，所以每小時備份不必輸入密碼 / `password` (12+ characters, typed twice) creates a random age key, locks it into `key.age`, and keeps only the public recipient locally, so scheduled backups never ask for it.
- **服務不停機的 SQLite 備份 / Live SQLite copies** — 用 SQLite backup API 複製（含 WAL 模式），再跑 `PRAGMA integrity_check` / Copied with SQLite's backup API, WAL included, then integrity-checked.
- **沒變就不上傳 / Skip when unchanged** — 每份備份算 manifest 的 SHA-256 指紋，與上次相同就不產生新檔 / A SHA-256 fingerprint of each manifest skips unchanged items.
- **保留策略 / Retention** — `keep 24 30`：保留最近 24 份，加上最近 30 天每天最新一份 / Keeps the last 24 copies plus the newest copy of each of the last 30 days.
- **上傳前把關 / Pre-upload checks** — GitHub vault 必須是私人 repo；compose 設定裡若有像金鑰的字串（GitHub、OpenAI、Anthropic、AWS、Google、Slack、JWT、PEM 私鑰、age 私鑰等）就拒絕備份 / A GitHub vault must be private, and settings that contain anything that looks like a key are refused.
- **演練 / Drill** — `drill` 在用完即丟的容器裡解開每一項的最新備份，核對每個檔案的 SHA-256 與 SQLite 完整性 / `drill` opens the latest copy of every item in a throwaway container and verifies checksums and SQLite integrity.
- **一個指令還原 / One-command restore** — 建立 volume、放回設定檔、clone 程式碼、放回已封存的金鑰檔、列出還缺的金鑰，最後印出 `docker compose up` 指令；`--start` 確認後直接啟動 / Creates volumes, restores settings, clones sources, restores sealed secrets, lists missing ones, and prints the start command; `--start` starts after you confirm.
- **絕不覆蓋 / Never overwrites** — 已存在的 volume、設定檔、程式資料夾、金鑰檔都保留不動 / Existing volumes, files, source folders and secrets are left alone.
- **並行還原測試 / Side-by-side restore** — `restore --prefix <前綴>` 只把 volume 還原成加上前綴的新名字，不動現有服務 / `restore --prefix` restores volumes under new prefixed names without touching anything else.
- **排程 / Scheduling** — macOS 用 launchd 每小時執行；Linux 印出 cron 設定 / Hourly via launchd on macOS; prints a cron line on Linux.
- **給儀表板的狀態 / Dashboard status** — `status --json` 輸出設定、加密、排程、每項最後備份時間、大小、份數與錯誤 / `status --json` for dashboards.
- **中英文訊息 / English and Chinese output** — `DOCKER_BACKUP_LANG` 或系統語系以 `zh` 開頭時顯示中文 / Chinese messages when the locale starts with `zh`.

## 3. 系統架構 / System Architecture

```mermaid
flowchart LR
    U["使用者 / User"] --> CLI
    subgraph HOST["Docker host - macOS or Linux"]
        CLI["docker-backup<br/>Bash CLI"]
        ARK[("~/.docker-backup<br/>config, recipient, key.age,<br/>state/, vault/")]
        STACK["Compose stack folder<br/>compose.yaml, scripts, .env"]
        VOL[("Docker volumes")]
        subgraph HELP["docker-backup-helper:0.2.1<br/>--network none, --cap-drop ALL"]
            PY["archive.py<br/>pack, unpack, lock, unlock"]
            TOOLS["age + zstd + python3<br/>alpine:3.22"]
        end
        LD["launchd plist or cron<br/>hourly"]
    end
    VAULT[("Private Git repo - vault<br/>data/*/*.age, key.age,<br/>docker-backup, helper/")]
    SRC["Source repositories"]
    LD -->|"docker-backup backup"| CLI
    CLI <--> ARK
    CLI -->|"copy listed files"| STACK
    VOL -->|"mounted read-only"| PY
    CLI -->|"docker run"| PY
    PY --> TOOLS
    PY -->|"encrypted .age"| CLI
    CLI -->|"git push --force-with-lease"| VAULT
    CLI -->|"gh / GitHub API: is it private?"| GH["GitHub"]
    VAULT -->|"git clone on a new machine"| CLI
    CLI -->|"restore: git clone"| SRC
```

| 元件 / Component | 職責 / Responsibility | 技術 / Tech |
|---|---|---|
| `docker-backup` | 所有指令、設定解析、鎖、vault 的 git 操作、保留策略、還原流程、排程 / All commands, config, locking, vault git, retention, restore, scheduling | Bash (`set -euo pipefail`, `umask 077`) |
| `helper/archive.py` | 打包（複製、SQLite 備份、金鑰掃描、manifest、tar → zstd → age）、解包與驗證、金鑰上鎖與解鎖 / Pack, unpack and verify, lock and unlock the key | Python 3 standard library, run with `python3 -I` |
| `helper/Dockerfile` | 輔助映像 `docker-backup-helper:0.2.1`，第一次用到時自動建置 / Helper image, built on first use | `alpine:3.22` + `python3 age zstd` |
| `~/.docker-backup/` | 設定、公鑰、鎖住的金鑰、狀態檔、vault 工作目錄 / Config, public key, locked key, state, vault working copy | Plain files, mode `077` umask |
| vault | 加密備份、`key.age`、程式副本、自動產生的 README / Encrypted backups, `key.age`, a copy of the program, generated README | Any Git remote; GitHub vaults are checked for privacy |
| `test/run.sh` | 端對端測試，用暫時的 volume 與本機 bare repo / End-to-end tests with temporary volumes and a local bare repo | Bash + Docker |

## 4. 主要流程 / Workflow

### 備份 / Backup

```mermaid
sequenceDiagram
    autonumber
    participant S as launchd or cron
    participant C as docker-backup
    participant G as GitHub
    participant V as vault working copy
    participant H as helper container
    S->>C: docker-backup backup
    C->>C: config present? recipient and key.age present? else exit 3
    C->>C: take lock ~/.docker-backup/lock
    C->>G: gh repo view or GET /repos/owner/name
    G-->>C: PRIVATE or 404, else refuse
    C->>V: first run: git fetch --depth 1 origin main
    C->>C: key.age in vault must match local key.age
    C->>H: _stack: config + listed files, SCAN=1
    H->>H: copy, refuse key-like content
    H->>H: fingerprint == last? print unchanged
    H-->>C: tar | zstd -10 | age -r recipient
    loop every volume in config
        C->>H: mount volume read-only, EXCLUDE patterns
        H->>H: SQLite backup API, integrity_check
        H-->>C: data/volume/STAMP.age or unchanged
    end
    C->>C: refuse files over 99 MB, prune by keep
    C->>V: write README.md, key.age, program copy
    C->>G: commit-tree with no parent, push --force-with-lease
    C->>V: reflog expire, gc --prune=now
    C->>C: state/last-ok, print Uploaded or No changes
```

1. 沒設定密碼時，`backup` 以結束碼 3 離開，什麼都不上傳；`schedule on` 也會拒絕。 / Without a password `backup` exits with code 3 and uploads nothing; `schedule on` refuses too.
2. vault 永遠只有一個沒有父節點的 commit（作者 `docker-backup`），所以修剪掉的舊備份真的會從 GitHub 消失。 / The vault always holds one parentless commit (author `docker-backup`), so pruned copies really leave GitHub.
3. 某一項失敗會記到 `state/<名稱>.err`，其他項目照樣上傳，最後整次以失敗結束。 / A failed item is written to `state/<name>.err`; the others are still uploaded and the run ends as failed.

### 還原 / Restore

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as docker-backup in the vault clone
    participant H as helper container
    participant D as Docker
    participant R as source repos
    U->>C: git clone vault, bash docker-backup restore
    C->>U: Backup password (hidden)
    U-->>C: password
    C->>H: unlock key.age in tmpfs /secret
    H-->>C: age secret key, held in memory only
    C->>H: unpack latest _stack
    H-->>C: config + files, SHA-256 verified
    loop every volume in config
        C->>D: volume exists? leave it alone
        C->>D: docker volume create, label docker-backup.restored
        C->>H: unpack into the empty volume, verify, restore owners and modes
    end
    C->>C: put stack files back, skip ones that differ
    C->>R: git clone each source that is missing
    C->>H: unpack _secrets if sealed, chmod 600
    C-->>U: missing secrets + docker compose -f ... up -d --build
    opt --start
        U-->>C: type yes after stopping the old machine
        C->>D: docker compose up -d --build
    end
```

1. 若本機還沒有金鑰，還原時會把 vault 的 `key.age` 與算出的公鑰存下來，新電腦接著用同一組密碼繼續備份。 / If this machine has no key yet, restore keeps the vault's `key.age` and derives the public key, so the new machine keeps backing up with the same password.
2. 某個 volume 解包失敗時會刪掉剛建的空 volume，並在最後提示「先不要啟動」。 / If unpacking a volume fails, the new empty volume is removed and you are told not to start yet.

## 5. 資料模型與介面 / Data Model & Interfaces

### CLI

| 指令 / Command | 說明 / Description |
|---|---|
| `docker-backup init <project>` | 產生 `~/.docker-backup/config`（`docker compose ls` 可看專案名稱） / Write the config |
| `docker-backup password` | 設定備份密碼，必須在終端機執行 / Set the backup password, terminal only |
| `docker-backup backup` | 執行一次備份 / Run one backup |
| `docker-backup status [--json]` | 每項最後備份或錯誤；`--json` 給儀表板 / Last copy or error per item |
| `docker-backup drill` | 解開並驗證每項最新備份 / Open and verify every latest copy |
| `docker-backup restore [vault-url] [--prefix P] [--start]` | 還原；在 vault clone 裡執行時不必給網址 / Restore; no URL needed inside a vault clone |
| `docker-backup schedule on｜off` | macOS launchd 每小時；Linux 印 cron 行 / Hourly schedule |
| `docker-backup secrets on｜off` | 是否把 `secret` 與 `volume-secret` 也加密備份 / Seal secret files into the vault or not |
| `docker-backup version` | 印出 `0.2.1` |

### 設定檔 / Config (`~/.docker-backup/config`)

一行一個設定，第一個字是鍵；可重複的鍵（`file`、`volume` 等）一行一個。 / One setting per line; repeatable keys take one line each.

```text
project       my-stack
vault         https://github.com/you/your-vault.git
stack         ~/services
compose       compose.yaml
profile       bot
file          compose.yaml
file          dockerfiles
volume        my-stack_data
label         my-stack_data Customer database
exclude       my-stack_data cache/*
source        https://github.com/you/app.git ~/code/app
secret        ~/services/.env
volume-secret my-stack_data .encryption-key
seal-secrets  no
keep          24 30
```

| 鍵 / Key | 說明 / Meaning |
|---|---|
| `project` | Compose 專案名稱 / Compose project name |
| `vault` | 備份 repo 網址；GitHub 網址會檢查是否私人 / Vault URL; GitHub URLs are checked for privacy |
| `stack` | compose 檔所在資料夾，可用 `~/` / Folder with the compose file |
| `compose` | 還原後啟動用的 compose 檔 / Compose file used to start after restore |
| `profile` | 啟動時加上的 `--profile` / Profiles added at start |
| `file` | `stack` 底下要備份的檔案或資料夾；`..`、`*.env`、`*.pem`、`*.key` 會被拒絕 / Files or folders under `stack`; `..`, `*.env`, `*.pem`, `*.key` are refused |
| `volume` | 要備份的 Docker volume / Docker volumes to back up |
| `label` | 給 `status --json` 用的顯示名稱 / Display name for `status --json` |
| `exclude` | volume 內排除的路徑樣式（fnmatch） / fnmatch patterns excluded inside a volume |
| `source` | `<git 網址> <路徑>`，還原時 clone / Cloned on restore |
| `secret` | 本機金鑰檔；預設只列出，`secrets on` 後加密備份 / Secret files; listed, or sealed after `secrets on` |
| `volume-secret` | volume 內的金鑰檔；沒開 `seal-secrets` 時從備份排除 / Secret inside a volume; excluded unless sealed |
| `seal-secrets` | `yes`／`no`，由 `secrets on｜off` 寫入 / Written by `secrets on/off` |
| `keep` | `<最近份數> <天數>`，預設 `24 30` / Recent copies and days, default `24 30` |

註解要獨立一行，行尾註解會被當成值。 / Put comments on their own line; a trailing comment becomes part of the value.

### 環境變數 / Environment variables

| 變數 / Variable | 預設 / Default | 說明 / Description |
|---|---|---|
| `DOCKER_BACKUP_HOME` | `~/.docker-backup` | 設定與狀態資料夾 / Config and state folder |
| `DOCKER_BACKUP_LABEL` | `com.docker-backup.hourly` | launchd 標籤（plist 在 `~/Library/LaunchAgents/`） / launchd label |
| `DOCKER_BACKUP_LANG` | 系統語系 / locale | `zh*` 顯示中文 / Chinese output |
| `DOCKER_BACKUP_PASSWORD_FILE` | （無 / none） | 從檔案讀密碼（測試用），否則在終端機輸入 / Read the password from a file instead of the terminal |

### 檔案 / Files

```text
~/.docker-backup/
├── config            # 設定 / settings
├── recipient         # age 公鑰 / age public key
├── key.age           # 用密碼鎖住的 age 私鑰 / private key locked by the password
├── lock/pid          # 執行中的鎖 / run lock
├── state/            # last-run, last-ok, last-upload, last-drill, <name>.sum, <name>.err, push.err
└── vault/            # vault 的 git 工作目錄 / vault working copy

<vault>/
├── README.md         # 每次備份自動產生 / generated on every backup
├── key.age
├── docker-backup     # 程式副本 / program copy
├── helper/{Dockerfile,archive.py}
└── data/
    ├── _stack/YYYYMMDDTHHMMSSZ.age      # config + file 清單 / config and files
    ├── _secrets/YYYYMMDDTHHMMSSZ.age    # 只在 seal-secrets yes / only when sealed
    └── <volume>/YYYYMMDDTHHMMSSZ.age
```

每個 `.age` 解開後是 PAX tar：`manifest.json`（根目錄權限，每筆的路徑、類型、mode、uid、gid、mtime、size、sha256、是否 SQLite）加上 `data/…`。 / Each `.age` decrypts to a PAX tar with `manifest.json` (root mode, and per entry path, type, mode, uid, gid, mtime, size, sha256, sqlite flag) plus `data/…`.

### `status --json`

```json
{"version":"0.2.1","configured":true,"encrypted":true,"sealed":false,"scheduled":true,"running":false,
 "lastRun":0,"lastOk":0,"lastUpload":0,"lastDrill":0,"vault":"https://github.com/you/your-vault.git","pushError":"",
 "items":[{"name":"_stack","label":"","last":0,"size":0,"copies":0,"error":""}],
 "secrets":[{"path":"~/services/.env","present":true}]}
```

時間欄位是 Unix 秒。 / Times are Unix seconds.

## 6. 技術棧 / Tech Stack

| 層 / Layer | 技術 / Technology | 選用原因 / Why |
|---|---|---|
| CLI | Bash | macOS 與 Linux 都內建，沒有安裝步驟 / Present on macOS and Linux, nothing to install |
| 打包 / Packing | Python 3 標準函式庫（`tarfile`、`sqlite3`、`hashlib`、`pty`） / standard library | 不需第三方套件；SQLite backup API 可在服務執行中複製 / No dependencies; live SQLite copies |
| 加密 / Encryption | [age](https://age-encryption.org)（X25519 收件者 + 密碼鎖住的私鑰） / recipient + passphrase-locked identity | 備份只需公鑰；還原才需要密碼 / Backups need only the public key |
| 壓縮 / Compression | zstd level 10 | 速度與壓縮率平衡 / Speed and ratio |
| 隔離 / Isolation | Docker 容器 `alpine:3.22`，`--network none`、`--cap-drop ALL` | 工具不用裝在主機上，且無法連網 / No host installs, no network |
| 儲存 / Storage | Git（任何遠端；GitHub 會檢查私人） / any remote | 不需另外的伺服器或雲端帳號 / No extra server or storage account |
| 排程 / Scheduling | launchd（macOS），cron（Linux，手動加） | 系統內建 / Built in |
| CI | GitHub Actions `ubuntu-latest` | 每次推送跑端對端測試 / End-to-end tests on every push |

## 7. 目錄結構 / Directory Layout

```text
.
├── docker-backup              # CLI（全部指令） / the CLI
├── helper/
│   ├── Dockerfile             # alpine:3.22 + python3 age zstd
│   └── archive.py             # pack / unpack / lock / unlock
├── test/
│   ├── run.sh                 # 22 個端對端測試 / 22 end-to-end checks
│   └── type-password.py       # 用 pty 模擬輸入密碼 / types the password through a pty
├── docs/promo.png             # 宣傳圖 / promo image
├── assets/brand/              # logo.{png,svg}, logo-dark.{png,svg}
├── .github/workflows/test.yml # CI：bash test/run.sh
├── README.md                  # 本文件（中英） / this file
├── README.zh-TW.md            # 中文指引 / Chinese pointer
└── LICENSE                    # MIT
```

## 8. 安裝與執行 / Setup & Run

需要 macOS 或 Linux，加上 Docker、Git、Bash；其他工具都在輔助容器裡。GitHub vault 的私人檢查會用 `gh`（若已登入）或匿名呼叫 GitHub API。 / Needs macOS or Linux with Docker, Git and Bash; everything else runs in the helper container. The GitHub privacy check uses `gh` if signed in, otherwise an anonymous GitHub API call.

1. **建立 vault / Create the vault** — 在 GitHub 建一個空的**私人** repo，只拿來放備份 / an empty **private** repository used only for backups.
2. **安裝與設定 / Install and configure**

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose project>   # 寫入 ~/.docker-backup/config
# 編輯 config：把 vault 改成你的私人 repo，檢查 file / volume / secret
./docker-backup password                 # 至少 12 個字，輸入兩次 / 12+ characters, twice
./docker-backup backup
./docker-backup drill                    # 確認備份打得開 / prove it opens
./docker-backup schedule on              # macOS 每小時；Linux 印出 cron 行
```

3. **還原到新電腦 / Restore on a new machine**

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore               # 只會問備份密碼 / asks only for the password
```

先停掉舊電腦上的同一組服務，再執行印出來的 `docker compose … up -d --build`，或加 `--start`。 / Stop the same services on the old machine first, then run the printed `docker compose … up -d --build`, or pass `--start`.

**常見訊息 / Common messages**

- `Encryption is not set up` — 先執行 `docker-backup password` / run `password` first.
- `Could not confirm that <owner/repo> is private` — vault 是公開的，或 `gh` 沒登入且 API 沒回 404 / the vault is public, or the check could not confirm privacy.
- `The vault is encrypted with a different password` — 這個 vault 已用別的密碼；先 `restore`，或換一個空 repo / restore first, or use an empty repository.
- `… data files cannot be copied safely while running` — PostgreSQL、MySQL/MariaDB、MongoDB 原始資料檔；先 dump 到 volume / dump the database into a volume first.
- `larger than GitHub's 100 MB file limit` — 單一備份超過 99 MB；用 `exclude` 排除快取等 / exclude caches.

## 9. 測試 / Testing

```bash
bash test/run.sh
```

需要正在執行的 Docker 與 `python3`。測試建立暫時的 volume、一個本機 bare repo 當 vault、`DOCKER_BACKUP_HOME` 指向暫存資料夾，結束時全部移除。 / Needs a running Docker and `python3`. It uses temporary volumes, a local bare repository as the vault and a temporary `DOCKER_BACKUP_HOME`, all removed afterwards.

22 項檢查涵蓋 / The 22 checks cover:

- 沒設密碼時拒絕備份與排程，也沒有上傳任何東西；密碼只能在終端機設定，太短或兩次不同會重問，任何地方都不留密碼或私鑰 / refusal without a password, nothing uploaded, terminal-only password, retries, nothing kept.
- 一邊寫入 WAL 模式 SQLite 一邊備份；沒變動時不上傳；`status --json` 是合法 JSON / backup during live SQLite writes, no-change skip, valid JSON.
- vault 的程式與本 repo 相同；vault 裡沒有任何明文 / the vault carries the same program and no plain text.
- 錯誤密碼被拒；`drill` 通過；還原後檔案、連結、擁有者、權限完全相同；資料庫沒有寫一半的交易 / wrong password, drill, identical files and owners, no half-written transactions.
- 空機器從 vault clone 完整還原；不覆蓋既有資料；新電腦能用同一密碼繼續備份；拒絕兩組密碼混用一個 vault / full restore on an empty machine, no overwrite, continued backups, no mixed passwords.
- `secrets on` 還原金鑰檔、`secrets off` 從 vault 移除；設定含金鑰時拒絕；拒絕複製 PostgreSQL 原始檔 / sealed secrets on and off, key-like settings refused, raw PostgreSQL refused.

2026-12-24 在 macOS（Docker Desktop）本機以 0.2.1 執行：`all 22 passed`。GitHub Actions（`ubuntu-latest`）在 0.2.0 時停在 `restore --prefix`（還原出來的設定檔屬於 root，`Permission denied`）；0.2.1（`c024127`）把還原的設定檔改回目前使用者所有後，CI 同樣 `all 22 passed`。 / On 2026-12-24 a local macOS run of 0.2.1 with Docker Desktop printed `all 22 passed`. On `ubuntu-latest`, GitHub Actions failed at `restore --prefix` under 0.2.0 (the restored settings belonged to root, `Permission denied`); after 0.2.1 (`c024127`) gave restored settings back to the current user, CI also prints `all 22 passed`.

## 10. 部署與 CI/CD / Deployment & CI/CD

```mermaid
flowchart LR
    DEV["git push / pull request"] --> GA["GitHub Actions<br/>test.yml, ubuntu-latest"]
    GA --> RUN["bash test/run.sh<br/>timeout 10 min"]
    DEV --> MAIN["main on GitHub"]
    MAIN --> CLONE["git clone docker-backup-kit"]
    CLONE --> INIT["init, password, backup"]
    INIT --> VAULT["private vault repo<br/>carries its own copy of the program"]
    VAULT --> NEW["new machine:<br/>bash docker-backup restore"]
```

| Workflow | 觸發 / Trigger | 做什麼 / What it does |
|---|---|---|
| `test.yml` | 每次 push 與 pull request / every push and pull request | `permissions: contents: read`，checkout 後執行 `bash test/run.sh`（10 分鐘上限） / runs the end-to-end tests |

沒有打包或發布流程：使用者直接 clone 本 repo。每次備份會把正在執行的 `docker-backup` 與 `helper/` 複製進 vault，所以 vault 本身就能還原，不需要再下載本 repo。 / There is no packaging or release step; you clone this repository. Every backup copies the running `docker-backup` and `helper/` into the vault, so the vault can restore without this repository.

## 11. 安全與限制 / Security & Limitations

**加密與金鑰 / Encryption and keys**

- 所有備份都用 age 加密；沒有設定密碼前，不會備份、不會上傳、也不能開排程。 / Every backup is age-encrypted; until a password is set nothing is backed up, uploaded or scheduled.
- 密碼不存在任何地方。它鎖住隨機的 age 私鑰（`key.age`，跟著備份上傳）；本機平常只有公鑰。解鎖在 `--tmpfs /secret` 裡進行，私鑰只留在記憶體。 / The password is stored nowhere. It locks a random age key (`key.age`, uploaded with the backups); the machine normally holds only the public key. Unlocking happens in a tmpfs and the key stays in memory.
- **忘記密碼就無法還原。** 拿到 vault 的人可以離線猜密碼，請用長、沒在別處用過的密碼（至少 12 個字）。 / **Forget the password and the backups are gone.** Anyone with a copy of the vault can guess offline, so use a long, unique password.
- 金鑰檔（`.env` 等）預設不上傳，只在還原時列出；`secrets on` 後才加密放入 vault。 / Secret files are not uploaded by default, only listed at restore; `secrets on` seals them into the vault.

**上傳前把關 / Pre-upload checks**

- GitHub vault 必須能確認為私人（`gh` 回報 `PRIVATE`，或匿名 API 回 404），否則不上傳；非 GitHub 的遠端不做這項檢查。 / A GitHub vault must be confirmed private, otherwise nothing is uploaded; non-GitHub remotes are not checked.
- `_stack`（compose 設定與 `file` 清單）會掃描常見金鑰格式，發現就拒絕；volume 內容不掃描，但會被加密。 / `_stack` is scanned for common key formats and refused on a match; volume contents are not scanned but are encrypted.

**隔離 / Isolation**

- 輔助容器：`--network none`、`--log-driver none`、`--cap-drop ALL`（只加回 `DAC_OVERRIDE`、`CHOWN`、`FOWNER`）、`no-new-privileges`；volume 唯讀掛載。 / Helper container with no network, no logs, minimal capabilities; volumes mounted read-only.
- 解包時拒絕 `..`、非一般檔案／資料夾／連結的項目，且目的地必須是空的。 / Unpacking refuses `..`, unexpected entry types and non-empty destinations.

**限制 / Limitations**

- 每個檔案各自一致；同時變動的一組檔案不保證是同一瞬間。 / Each file is consistent; files changed together may not be from the same instant.
- 拒絕 PostgreSQL、MySQL/MariaDB、MongoDB 原始資料檔；請先 dump。 / Raw database server files are refused; dump them first.
- 不備份 bind mount；`init` 以註解列出。 / Bind mounts are not backed up.
- 單一備份檔上限 99 MB（GitHub 單檔 100 MB）。 / 99 MB per archive.
- vault 只留一個 commit 並以 force-with-lease 推送，vault 的 `README.md` 每次備份都會被重寫；請用專門的 repo。 / The vault keeps one commit, is force-pushed with lease, and its `README.md` is rewritten on every backup; use a dedicated repository.
- 能寫入 vault 的人可以換掉備份；只從自己掌控的 repo 還原。 / Anyone who can write to the vault can replace a backup; restore only from a repository you control.
- 排程只自動化 macOS；Linux 要自己加 cron。 / Scheduling is automated on macOS only; on Linux you add the cron line yourself.

## 12. 開發方法與歷程 / Development Method & History

### 開發方法 / Method

- **AI 協作開發 / AI-assisted development** — 本 README 之前的 8 個 commit 都在 2026-12-24，由同一位作者提交並帶 `Co-Authored-By: Claude` 標記。 / The eight commits before this README all landed on 2026-12-24 from one author, each with a Claude co-author trailer.
- **端對端測試優先 / End-to-end tests** — 每個行為都對應 `test/run.sh` 的一項，跑在真的 Docker 與真的 git repo 上，不用 mock。 / Each behaviour has a check in `test/run.sh` against real Docker and a real git repository, without mocks.
- **安全預設 / Safe defaults** — 沒有加密就拒絕、公開 repo 就拒絕、看起來像金鑰就拒絕、絕不覆蓋既有資料。 / Refuse without encryption, refuse public vaults, refuse key-like content, never overwrite.

### 時間軸 / Timeline

```mermaid
timeline
    title docker-backup-kit history, 2026-12-24
    01h49 : dockark 0.1.0, encrypted Docker backup and one-command restore
    01h54 : Renamed docker-backup-kit : labels and a key setup test
    09h29 : Password typed twice instead of a generated recovery key
    16h35 : Test that the private vault carries the same program
    16h44 : Promo image
    17h38 : Refuse to schedule without encryption on Linux too
    17h39 : Name the test vault branch explicitly
    17h41 : 0.2.1, restore on Linux gives settings to the user, not root
```

### 關鍵決策 / Key Decisions

| 日期 / Date | 決策 / Decision | 原因 / Why | 影響 / Impact |
|---|---|---|---|
| 2026-12-24 | 從 `dockark` 改名為 docker-backup-kit（`b017d94`） / Renamed from `dockark` | Commit 只記錄改動 / Only the change is recorded | 指令名 `docker-backup`、launchd 標籤 `com.docker-backup.hourly` / CLI and label names |
| 2026-12-24 | 改用自己輸入兩次的密碼，取代產生的復原金鑰（`4f5b631`） / Password typed twice instead of a generated recovery key | Commit 只記錄改動 / Only the change is recorded | `key.age` 由密碼鎖住並放進 vault，新電腦只需記得密碼 / Only the password is needed on a new machine |
| 2026-12-24 | 測試 vault 帶著與本 repo 相同的程式（`c92afe0`） / Test that the vault carries the same program | Commit 只記錄改動 / Only the change is recorded | vault 可獨立還原 / The vault restores on its own |
| 2026-12-24 | Linux 上沒有加密也拒絕排程（`92ed7af`） / Refuse to schedule without encryption on Linux too | Commit 只記錄改動 / Only the change is recorded | macOS 與 Linux 行為一致 / Same rule on both platforms |
| 2026-12-24 | 0.2.1：還原的設定與金鑰檔改為目前使用者所有（`c024127`） / 0.2.1: restored settings and secrets belong to the user | 在 Linux 上它們原本屬於 root（commit 訊息） / On Linux they belonged to root (commit message) | Linux CI 通過 / Linux CI passes |

## 13. 術語表 / Glossary

| 術語 / Term | 說明 / Meaning |
|---|---|
| Vault | 放加密備份的私人 Git repo / The private Git repository holding encrypted backups |
| age | 簡單的檔案加密工具與格式 / A simple file encryption tool and format |
| Recipient | age 公鑰，用來加密，本機保存在 `recipient` / age public key used to encrypt |
| `key.age` | 用備份密碼鎖住的 age 私鑰 / The age private key locked by the backup password |
| `_stack` | compose 設定與 `file` 清單的備份項目 / The item holding config and listed files |
| `_secrets` | `secrets on` 後的金鑰檔備份項目 / The sealed-secrets item |
| Seal | 把金鑰檔加密放進 vault / Encrypt secret files into the vault |
| Drill | 解開並驗證最新備份的演練 / A test restore that verifies the latest copies |
| Manifest | 每份備份內的檔案清單與 SHA-256 / Per-archive list of entries and checksums |
| Fingerprint | manifest 的 SHA-256，用來判斷沒變動 / Hash of the manifest used to skip unchanged items |
| WAL | SQLite 的預寫日誌模式 / SQLite write-ahead logging |
| Bind mount | 把主機資料夾掛進容器；本工具不備份 / A host folder mounted into a container; not backed up |
| force-with-lease | 只在遠端仍是預期狀態時才強制推送 / Force push only if the remote is as expected |
| launchd | macOS 的服務與排程管理 / macOS service and schedule manager |

## 14. 版本、作者與授權 / Versioning, Author & License

版本號寫在 `docker-backup` 的 `VERSION`（目前 `0.2.1`），輔助映像標籤 `docker-backup-helper:0.2.1` 跟著它；`docker-backup version` 會印出。 / The version lives in `VERSION` inside `docker-backup` (now `0.2.1`); the helper image tag follows it.

- 作者 / Author: Chase Tseng · https://chase5ws.com · GitHub [@chase5ws](https://github.com/chase5ws)
- 專案 / Project: https://github.com/chase5ws/docker-backup-kit
- 問題與回報 / Questions and bug reports: support@chase5ws.com，或開 issue／PR / or open an issue or PR
- 授權 / License: MIT（見 [LICENSE](../LICENSE)） / MIT (see [LICENSE](../LICENSE))
