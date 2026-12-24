# docker-backup-kit

[繁體中文](README.zh-TW.md)

Back up the Docker Compose services on your machine to a private Git repository, encrypted. When the machine dies: install Docker, clone the repository, run one command.

Think of it as a SQL dump for a whole Docker host: compose files are the schema, volumes are the rows.

| Needed to rebuild | Where it goes |
|---|---|
| Compose files, Dockerfiles, scripts | encrypted in the vault |
| Volume data | encrypted in the vault |
| Source code | cloned again from its own repository |
| Images | rebuilt or pulled again, not stored |
| Secret files | listed only, or encrypted in the vault if you turn it on |

## Requirements

Docker, Git and Bash on macOS or Linux. Everything else runs in a small helper container without network access.

## Set up

```bash
git clone https://github.com/chase5ws/docker-backup-kit.git && cd docker-backup-kit
./docker-backup init <compose project>   # writes ~/.docker-backup/config; see `docker compose ls`
./docker-backup password                 # choose a backup password, typed twice
./docker-backup backup
./docker-backup schedule on              # hourly on macOS; prints a cron line on Linux
```

Create an empty **private** repository first and set it as `vault` in `~/.docker-backup/config`. Nothing is backed up or uploaded until the password is set.

The password is not stored anywhere. It locks a random [age](https://age-encryption.org) key, and the locked key (`key.age`) is uploaded with the backups; the machine only uses the public half, so hourly backups never ask for the password. **Forget the password and the backups are gone.** Anyone who gets a copy of the vault can try to guess it, so choose a long one you use nowhere else (at least 12 characters).

## Restore on a new machine

```bash
git clone https://github.com/you/your-vault.git && cd your-vault
bash docker-backup restore
```

It creates the volumes, puts the settings back, clones the sources, lists any secret files you still need, and prints the command that starts everything. You only type your backup password. Existing volumes and files are never overwritten. Stop the services on the old machine before starting them on the new one.

## Check that it works

`docker-backup drill` decrypts the latest copy of everything in a throwaway container and verifies every checksum and SQLite database. Run it after the first backup and now and then after that.

## Config

One setting per line in `~/.docker-backup/config`:

```
project      my-stack
vault        https://github.com/you/your-vault.git
stack        ~/services                 # folder with the compose file
compose      compose.yaml
profile      bot
file         compose.yaml               # files or folders inside stack
file         dockerfiles
volume       my-stack_data
label        my-stack_data Customer database
exclude      my-stack_data cache/*
source       https://github.com/you/app.git ~/code/app
secret       ~/services/.env
volume-secret my-stack_data .encryption-key
seal-secrets no                         # yes: encrypt secret files into the vault too
keep         24 30                      # last 24 copies, plus one a day for 30 days
```

Comments at the end of a line are for this README only; put comments on their own line.

## What it does and does not do

- SQLite databases, including WAL mode, are copied with SQLite's backup API while the service keeps running. Volumes are mounted read-only.
- Other files are copied until they hold still. Each file is consistent; a set of files changed together may not be.
- Raw PostgreSQL, MySQL and MongoDB data files are refused. Dump them into a volume and back that up.
- Bind mounts are not backed up; `init` lists them as comments.
- One archive may be at most 99 MB, because of GitHub's file limit.
- Before each upload it checks that a GitHub vault is private, and that the settings contain nothing that looks like a key.
- The vault keeps one commit and is force-pushed (with lease) so old copies can be removed. Use a repository made only for this.
- Anyone who can write to the vault can replace a backup. Only restore from a repository you control.

`docker-backup status --json` is there for dashboards.

## Test

```bash
bash test/run.sh
```

Uses temporary volumes and a temporary local repository, and removes them afterwards.

## License

MIT
