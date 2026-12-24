# docker-backup-kit

[English](README.md)

把這台電腦上的 Docker Compose 服務加密備份到私人 Git repo。電腦壞了，在新電腦裝好 Docker、下載那個 repo、執行一個指令就能還原。

可以想成整台 Docker 的 SQL dump：compose 是資料表結構，volume 是資料。

| 重建需要的東西 | 放在哪裡 |
|---|---|
| compose、Dockerfile、腳本 | 加密後放進備份 repo |
| volume 裡的資料 | 加密後放進備份 repo |
| 程式碼 | 從各自的 repo 重新下載 |
| 映像 | 重新建置或下載，不存 |
| 金鑰檔 | 預設只列出名稱；打開選項才會加密備份 |

## 需要什麼

macOS 或 Linux，加上 Docker、Git、Bash。其他都在一個不能連網的小容器裡執行。

## 設定

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose 專案名稱>   # 產生 ~/.docker-backup/config，名稱看 docker compose ls
./docker-backup password                 # 自己設備份密碼，輸入兩次確認
./docker-backup backup
./docker-backup schedule on              # macOS 每小時一次；Linux 會印出 cron 設定
```

先建一個空的**私人** repo，填到 `~/.docker-backup/config` 的 `vault`。密碼設定好之前，不會備份也不會上傳任何東西。

密碼不會存在任何地方。它用來鎖住一把隨機的 [age](https://age-encryption.org) 金鑰，鎖好的金鑰（`key.age`）會跟著備份一起上傳；平常備份只用公開的那一半，所以每小時備份不會再問密碼。**忘記密碼，備份就打不開了。** 拿到備份 repo 的人可以一直猜密碼，請用長一點、沒在別處用過的（至少 12 個字）。

## 在新電腦還原

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore
```

會建立 volume、放回設定、下載程式碼、列出還缺的金鑰檔，最後印出啟動指令。過程只要輸入備份密碼。已存在的 volume 和檔案不會被覆蓋。啟動前先停掉舊電腦上的服務。

## 確認備份真的能用

`docker-backup drill` 會在用完即丟的容器裡解開最新的每一份備份，核對所有檔案與 SQLite 資料庫。第一次備份後跑一次，之後偶爾跑。

## 限制

- SQLite（含 WAL）用官方備份方式複製，服務不用停；volume 以唯讀掛載。
- 其他檔案逐一複製到內容穩定為止。單一檔案是完整的，但同時變動的一組檔案不保證是同一瞬間。
- 不直接複製 PostgreSQL、MySQL、MongoDB 的資料檔，請先 dump 到 volume 再備份。
- 不備份 bind mount，`init` 會用註解列出來。
- 單一備份檔最多 99 MB（GitHub 上限）。
- 每次上傳前會確認 GitHub repo 是私人的，設定檔裡也沒有像金鑰的內容。
- 備份 repo 只留一個 commit，會用 force-with-lease 推送，才能刪掉舊備份。請用專門的 repo。
- 能寫入備份 repo 的人可以換掉備份，只從自己掌控的 repo 還原。

設定檔格式見[英文說明](README.md#config)。測試：`bash test/run.sh`。授權：MIT。
