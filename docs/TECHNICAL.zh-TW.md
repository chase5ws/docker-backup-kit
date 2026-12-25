# docker-backup-kit 技術文件（中文精簡版）

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/brand/logo-dark.png"><img src="../assets/brand/logo.png" width="128" alt="docker-backup-kit logo"></picture></p>

把 Docker Compose 服務用 age 加密備份到私人 Git repo，新電腦一個指令還原。

完整的中英對照說明（架構、流程、設定檔、測試、安全與限制）在 [README.md](TECHNICAL.md)。這裡只放最短的上手步驟。

> 這是改版前的中文精簡說明；使用說明看 [README](../README.zh-TW.md)，完整技術文件看 [TECHNICAL.md](TECHNICAL.md)。

## 快速開始

需要 macOS 或 Linux，加上 Docker、Git、Bash。先在 GitHub 建一個空的**私人** repo 當 vault。

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose 專案名稱>   # 產生 ~/.docker-backup/config，名稱看 docker compose ls
# 編輯 config，把 vault 改成你的私人 repo
./docker-backup password                 # 至少 12 個字，輸入兩次
./docker-backup backup
./docker-backup drill                    # 確認備份打得開
./docker-backup schedule on              # macOS 每小時一次；Linux 會印出 cron 設定
```

## 在新電腦還原

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore
```

只會問備份密碼。已存在的 volume 和檔案不會被覆蓋。啟動前先停掉舊電腦上的服務。

## 重點

- 沒設定備份密碼之前，不會備份、不會上傳，也不能開排程。
- 密碼不存在任何地方；忘記密碼就無法還原。
- 上傳前確認 GitHub vault 是私人的，compose 設定裡有像金鑰的內容就拒絕。
- 金鑰檔（`.env` 等）預設只列出名稱，`docker-backup secrets on` 後才加密放進 vault。
- 測試：`bash test/run.sh`。授權：MIT（見 [LICENSE](../LICENSE)）。
