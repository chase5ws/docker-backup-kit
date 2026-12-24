#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
BIN="$PWD/docker-backup" ID="dbktest$$" T="$(mktemp -d)" N=0
export DOCKER_BACKUP_HOME="$T/home" DOCKER_BACKUP_LABEL="com.docker-backup.test$$" DOCKER_BACKUP_LANG=en
unset DOCKER_BACKUP_PASSWORD_FILE
A="$ID-app" B="$ID-db"
finish() {
  docker rm -f "$ID-writer" >/dev/null 2>&1 || true
  docker volume ls -q --filter "name=$ID" | xargs -n1 docker volume rm >/dev/null 2>&1 || true
  rm -rf "${T:?}"
}
trap finish EXIT
ok() { N=$((N + 1)); echo "ok $N - $1"; }
no() { echo "FAIL - $1" >&2; exit 1; }
has() { grep -qF -- "$2" <<< "$1" || no "$3 (got: $1)"; }
refuse() { local why="$1" want="$2" out; shift 2; if out="$("$@" 2>&1 </dev/null)"; then no "$why"; fi; has "$out" "$want" "$why"; ok "$why"; }
inv() { docker run --rm --entrypoint sh -v "$1:/v" docker-backup-helper:0.2.0 -c "$2"; }
state() { inv "$1" 'cd /v; find . -not -name "*-wal" -not -name "*-shm" -exec stat -c "%n %a %u %g" {} + | sort; find . -type f -not -name "*.db*" -exec sha256sum {} + | sort'; }

docker build -q -t docker-backup-helper:0.2.0 helper >/dev/null
docker volume create "$A" >/dev/null; docker volume create "$B" >/dev/null
inv "$A" 'cd /v; mkdir -p "a b/c"; echo hello > "a b/c/中文.txt"; ln -s "a b/c/中文.txt" link; echo x > run; chmod 751 run; echo k > .hidden-key; chown -R 10001:10002 "a b"; chmod 700 /v'
docker run -d --name "$ID-writer" --entrypoint python3 -v "$B:/v" docker-backup-helper:0.2.0 -c '
import sqlite3,time
d=sqlite3.connect("/v/live.db",isolation_level=None); d.execute("pragma journal_mode=wal"); d.execute("pragma wal_autocheckpoint=0")
d.execute("create table t(a,b)"); i=0
while True:
    d.execute("begin"); d.execute("insert into t values(?,?)",(i,i)); d.execute("insert into t values(?,?)",(-i,i)); d.execute("commit"); i+=1; time.sleep(.002)' >/dev/null

mkdir -p "$T/stack/sub" "$T/home" "$T/keys"; git init -q --bare -b main "$T/vault.git"; git init -q "$T/src"; git -C "$T/src" -c user.name=t -c user.email=t@t commit -q --allow-empty -m a
echo "services: {}" > "$T/stack/compose.yaml"; echo z > "$T/stack/sub/z"; echo "TOKEN=1" > "$T/keys/app.env"
cat > "$T/home/config" <<C
project test
vault $T/vault.git
stack $T/stack
compose compose.yaml
file compose.yaml
file sub
volume $A
volume $B
volume-secret $A .hidden-key
label $A My app data
source $T/src $T/newsrc
secret $T/keys/app.env
C

refuse "refuses to back up before encryption is set up" "Encryption is not set up" "$BIN" backup
refuse "refuses to schedule before encryption is set up" "Encryption is not set up" "$BIN" schedule on
[ -z "$(git -C "$T/vault.git" for-each-ref)" ] || no "uploaded without encryption"; ok "nothing was uploaded"
refuse "sets a password only in a terminal" "terminal" "$BIN" password

echo 'correct horse 電池 staple' > "$T/password"; echo 'wrong horse battery' > "$T/wrong"
python3 test/type-password.py "$T/password" "$BIN" || no "password setup failed"
grep -q '^age1' "$T/home/recipient" && ! grep -rqE 'AGE-SECRET|correct horse' "$T/home" || no "a secret was kept"; ok "password is typed twice, short or mismatched ones are asked again, and none is kept"
has "$("$BIN" backup)" "Uploaded: _stack $A $B" "first backup"; ok "backs up while the database is being written"
docker stop -t 1 "$ID-writer" >/dev/null
"$BIN" backup >/dev/null
has "$("$BIN" backup)" "No changes" "unchanged"; ok "skips upload when nothing changed"
python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["encrypted"] and d["lastOk"] and len(d["items"])==3 and all(i["copies"] and not i["error"] for i in d["items"]) and not d["running"] and d["items"][1]["label"]=="My app data" and not d["items"][2]["label"], d' <<< "$("$BIN" status --json)"; ok "status is valid JSON"

git clone -q "$T/vault.git" "$T/clone"
for f in docker-backup helper/Dockerfile helper/archive.py; do cmp "$f" "$T/clone/$f" || no "the vault has a different $f"; done; ok "the private vault carries the same program as this repository"
if LC_ALL=C grep -rqaE 'hello|TOKEN|SQLite format|correct horse|AGE-SECRET-KEY-1[A-Z0-9]' "$T/clone/data" "$T/clone/key.age"; then no "plain text in the vault"; fi; ok "vault holds no plain text"
export DOCKER_BACKUP_PASSWORD_FILE="$T/wrong"
refuse "refuses a wrong password" "Wrong password" "$BIN" restore --prefix "$ID-x-"
export DOCKER_BACKUP_PASSWORD_FILE="$T/password"
has "$("$BIN" drill)" "Drill passed" drill; ok "drill opens and verifies every backup"

"$BIN" restore --prefix "$ID-r-" >/dev/null
inv "$A" 'rm /v/.hidden-key'
[ "$(state "$A")" = "$(state "$ID-r-$A")" ] || { diff <(state "$A") <(state "$ID-r-$A") >&2; no "restored files differ"; }; ok "files, links, owners and modes come back identical"
docker run --rm --entrypoint python3 -v "$ID-r-$B:/v" docker-backup-helper:0.2.0 -c '
import sqlite3; d=sqlite3.connect("/v/live.db"); n=d.execute("select count(*),count(distinct b) from t").fetchone()
assert d.execute("pragma integrity_check").fetchone()[0]=="ok" and n[0]==2*n[1]>0, n'; ok "live database comes back intact, no half-written transactions"

docker rm "$ID-writer" >/dev/null; docker volume rm "$A" "$B" >/dev/null
mv "$T/stack" "$T/old-stack"; mv "$T/keys" "$T/old-keys"; export DOCKER_BACKUP_HOME="$T/newhome"
out="$(cd "$T" && bash "$T/clone/docker-backup" restore)"
has "$out" "✓ $A" "new machine volume"; has "$out" "$T/keys/app.env" "lists missing secrets"; has "$out" "$A → .hidden-key" "lists secrets inside volumes"
cmp "$T/stack/compose.yaml" "$T/old-stack/compose.yaml" && cmp "$T/stack/sub/z" "$T/old-stack/sub/z" && [ -d "$T/newsrc/.git" ] || no "stack or sources missing"
ok "a clone of the vault restores everything on an empty machine"
inv "$A" 'echo newer > /v/run'; echo mine > "$T/stack/compose.yaml"
out="$(bash "$T/clone/docker-backup" restore)"; has "$out" "left alone" "keeps"
[ "$(inv "$A" 'cat /v/run')" = newer ] && [ "$(cat "$T/stack/compose.yaml")" = mine ] || no "overwrote data"; ok "restore never overwrites existing data"

cp -R "$T/vault.git" "$T/vault.keep"; "$BIN" backup >/dev/null || no "new machine cannot continue backing up"; "$BIN" drill >/dev/null || no "new machine drill"; rm -rf "${T:?}/vault.git"; mv "$T/vault.keep" "$T/vault.git"; ok "the new machine keeps backing up with the same password"
mkdir "$T/other"; cp "$T/home/config" "$T/other/"; DOCKER_BACKUP_HOME="$T/other" python3 test/type-password.py "$T/password" "$BIN" || no "second setup failed"
DOCKER_BACKUP_HOME="$T/other" refuse "refuses to mix two passwords in one vault" "different password" "$BIN" backup

export DOCKER_BACKUP_HOME="$T/home"; rm -rf "${T:?}/keys" "${T:?}/stack"; mv "$T/old-keys" "$T/keys"; mv "$T/old-stack" "$T/stack"
"$BIN" secrets on >/dev/null; "$BIN" backup >/dev/null; mv "$T/keys" "$T/old-keys"
out="$("$BIN" restore)"; [ "$(cat "$T/keys/app.env")" = TOKEN=1 ] || no "sealed secret"; ok "sealed secrets are restored when turned on"
"$BIN" secrets off >/dev/null; "$BIN" backup >/dev/null
[ -z "$(git -C "$T/vault.git" ls-tree -r --name-only main | grep _secrets || true)" ] || no "secrets left behind"; ok "turning it off removes secrets from the vault"

printf 'ghp_%s\n' "$(printf 'a%.0s' $(seq 36))" > "$T/stack/sub/z"
refuse "refuses settings that contain a key" "contains a key" "$BIN" backup
echo z > "$T/stack/sub/z"; inv "$A" 'echo 17 > /v/PG_VERSION'
refuse "refuses to copy raw PostgreSQL files" "PostgreSQL" "$BIN" backup
echo "all $N passed"
