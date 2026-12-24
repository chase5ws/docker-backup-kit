import fnmatch, hashlib, io, json, os, pty, re, shutil, sqlite3, stat, subprocess, sys, tarfile, unicodedata

SQLITE = b"SQLite format 3\0"
SERVERS = {"PG_VERSION": "PostgreSQL", "ibdata1": "MySQL/MariaDB", "WiredTiger": "MongoDB"}
SECRET = re.compile(rb"sk-ant-[\w-]{20,}|\bsk-(?:proj-)?[A-Za-z0-9]{32,}|\bgh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|\bAIza[\w-]{35}|\bxox[abprs]-[\w-]{10,}|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|\beyJ[\w-]{20,}\.eyJ[\w-]{20,}|\b[MNO][\w-]{23,25}\.[\w-]{6}\.[\w-]{27,}|AGE-SECRET-KEY-1")


class Failure(Exception):
    pass


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def is_sqlite(path):
    with open(path, "rb") as f:
        return f.read(16) == SQLITE


def uri(path):
    return path.replace("%", "%25").replace("?", "%3f").replace("#", "%23")


def check_sqlite(path):
    db = sqlite3.connect(f"file:{uri(path)}?mode=ro&immutable=1", uri=True)
    try:
        return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()


def has_wal(path):
    return os.path.exists(path + "-wal") and os.path.getsize(path + "-wal") > 0


def copy_sqlite(src, dst):
    def attempt(options):
        if os.path.exists(dst):
            os.remove(dst)
        a = sqlite3.connect(f"file:{uri(src)}?mode=ro{options}", uri=True, timeout=30)
        b = sqlite3.connect(dst)
        try:
            a.backup(b)
        finally:
            a.close()
            b.close()

    try:
        attempt("")
    except sqlite3.Error:
        if has_wal(src):
            raise
        before = os.stat(src)
        attempt("&immutable=1")
        after = os.stat(src)
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size) or has_wal(src):
            raise Failure(f"database changed while copying: {os.path.basename(src)}")
    if not check_sqlite(dst):
        raise Failure(f"database failed its integrity check: {os.path.basename(src)}")


def copy_file(src, dst):
    for _ in range(5):
        a = os.stat(src)
        shutil.copyfile(src, dst)
        b = os.stat(src)
        if (a.st_mtime_ns, a.st_size) == (b.st_mtime_ns, b.st_size) and os.path.getsize(dst) == b.st_size:
            return
    raise Failure(f"file kept changing while copying: {os.path.basename(src)}")


def excluded(rel, patterns):
    parts = rel.split("/")
    return any(fnmatch.fnmatchcase("/".join(parts[: i + 1]), p) for i in range(len(parts)) for p in patterns)


def listing(root, patterns):
    for base, dirs, names in os.walk(root):
        for name in sorted(dirs + names):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root)
            if rel == "lost+found" or excluded(rel, patterns):
                if name in dirs:
                    dirs.remove(name)
                continue
            if name in SERVERS and name in names:
                raise Failure(f"{SERVERS[name]} data files cannot be copied safely while running; back up a dump instead")
            yield rel, path


def collect(root, stage, patterns, scan):
    rows, databases = [], set()
    files = sorted(listing(root, patterns))
    for rel, path in files:
        try:
            if stat.S_ISREG(os.lstat(path).st_mode) and is_sqlite(path):
                databases.add(rel)
        except FileNotFoundError:
            pass
    sidecars = {d + s for d in databases for s in ("-wal", "-shm", "-journal")}
    for i, (rel, path) in enumerate(files):
        if rel in sidecars:
            continue
        try:
            info = os.lstat(path)
            row = {"path": rel, "mode": stat.S_IMODE(info.st_mode), "uid": info.st_uid, "gid": info.st_gid, "mtime": int(info.st_mtime)}
            if stat.S_ISDIR(info.st_mode):
                row["type"] = "dir"
            elif stat.S_ISLNK(info.st_mode):
                row.update(type="link", target=os.readlink(path))
            elif stat.S_ISREG(info.st_mode):
                copy = os.path.join(stage, str(i))
                (copy_sqlite if rel in databases else copy_file)(path, copy)
                if scan:
                    with open(copy, "rb") as f:
                        if SECRET.search(f.read()):
                            raise Failure(f"looks like it contains a key: {rel}")
                row.update(type="file", size=os.path.getsize(copy), sha256=digest(copy), sqlite=rel in databases, copy=copy)
            else:
                continue
        except FileNotFoundError:
            continue
        rows.append(row)
    top = os.stat(root)
    return {"root": {"mode": stat.S_IMODE(top.st_mode), "uid": top.st_uid, "gid": top.st_gid}, "entries": rows}


def fingerprint(manifest):
    rows = [{k: v for k, v in r.items() if k not in ("copy", "mtime")} for r in manifest["entries"]]
    return hashlib.sha256(json.dumps([manifest["root"], rows], sort_keys=True).encode()).hexdigest()


def write_archive(manifest, stream):
    with tarfile.open(fileobj=stream, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        public = {"root": manifest["root"], "entries": [{k: v for k, v in r.items() if k != "copy"} for r in manifest["entries"]]}
        body = json.dumps(public).encode()
        head = tarfile.TarInfo("manifest.json")
        head.size = len(body)
        tar.addfile(head, io.BytesIO(body))
        for r in manifest["entries"]:
            t = tarfile.TarInfo("data/" + r["path"])
            t.mode, t.uid, t.gid, t.mtime = r["mode"], r["uid"], r["gid"], r["mtime"]
            if r["type"] == "dir":
                t.type = tarfile.DIRTYPE
                tar.addfile(t)
            elif r["type"] == "link":
                t.type, t.linkname = tarfile.SYMTYPE, r["target"]
                tar.addfile(t)
            else:
                t.size = r["size"]
                with open(r["copy"], "rb") as f:
                    tar.addfile(t, f)


def pack():
    e = os.environ
    os.makedirs("/stage", mode=0o700)
    manifest = collect("/src", "/stage", [p for p in e.get("EXCLUDE", "").split("\n") if p], e.get("SCAN") == "1")
    total = fingerprint(manifest)
    if total == e.get("LAST"):
        print("unchanged")
        return
    out = "/out/" + e["NAME"]
    with open(out + ".part", "wb") as f:
        age = subprocess.Popen(["age", "-r", e["RECIPIENT"]], stdin=subprocess.PIPE, stdout=f)
        zstd = subprocess.Popen(["zstd", "-q", "-10", "-c"], stdin=subprocess.PIPE, stdout=age.stdin)
        age.stdin.close()
        write_archive(manifest, zstd.stdin)
        zstd.stdin.close()
        if zstd.wait() or age.wait():
            raise Failure("encryption failed")
    os.chown(out + ".part", *map(int, e["OWNER"].split(":")))
    os.rename(out + ".part", out)
    print(total)


def extract(stream, root):
    manifest, links = None, []
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for m in tar:
            if m.name == "manifest.json" and manifest is None:
                manifest = json.load(tar.extractfile(m))
                continue
            if not m.name.startswith("data/") or ".." in m.name.split("/") or not (m.isreg() or m.isdir() or m.issym()):
                raise Failure("unexpected entry in backup")
            target = os.path.join(root, m.name[5:])
            if m.issym():
                links.append((m.linkname, target))
            elif m.isdir():
                os.makedirs(target, exist_ok=True)
            else:
                with open(target, "xb") as f:
                    shutil.copyfileobj(tar.extractfile(m), f)
    for source, target in links:
        os.symlink(source, target)
    return manifest


def verify(root, manifest, owner):
    count = databases = 0
    for r in reversed(manifest["entries"]):
        path = os.path.join(root, r["path"])
        if r["type"] == "link":
            if os.readlink(path) != r["target"]:
                raise Failure(f"does not match the backup: {r['path']}")
        elif r["type"] == "file":
            count += 1
            if digest(path) != r["sha256"]:
                raise Failure(f"does not match the backup: {r['path']}")
            if r["sqlite"]:
                databases += 1
                if not check_sqlite(path):
                    raise Failure(f"database is damaged: {r['path']}")
        if owner:
            os.chown(path, r["uid"], r["gid"], follow_symlinks=False)
        if r["type"] != "link":
            os.chmod(path, r["mode"])
            os.utime(path, (r["mtime"], r["mtime"]))
    if owner:
        top = manifest["root"]
        os.chown(root, top["uid"], top["gid"])
        os.chmod(root, top["mode"])
    return count, databases


def unpack():
    root = "/dst"
    os.makedirs(root, exist_ok=True)
    if [n for n in os.listdir(root) if n != "lost+found"]:
        raise Failure("destination is not empty")
    key = sys.stdin.buffer.read()
    age = subprocess.Popen(["age", "-d", "-i", "-", "/in.age"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    zstd = subprocess.Popen(["zstd", "-q", "-d", "-c"], stdin=age.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    age.stdout.close()
    try:
        age.stdin.write(key)
        age.stdin.close()
    except BrokenPipeError:
        pass
    try:
        manifest = extract(zstd.stdout, root)
    except (tarfile.ReadError, EOFError):
        manifest = None
    zstd.stdout.read()
    if zstd.wait() or age.wait() or manifest is None:
        raise Failure("cannot open the backup: wrong key or damaged file")
    result = verify(root, manifest, os.environ.get("KEEP_OWNER", "1") == "1")
    if os.environ.get("OWNER"):
        owner = tuple(map(int, os.environ["OWNER"].split(":")))
        for folder, folders, files in os.walk(root):
            for name in folders + files:
                os.chown(os.path.join(folder, name), *owner, follow_symlinks=False)
        os.chown(root, *owner)
    print("%d %d" % result)


def answer(args, password):
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp(args[0], args)
    seen = b""
    while True:
        try:
            chunk = os.read(fd, 4096)
        except OSError:
            break
        if not chunk:
            break
        seen += chunk
        if re.search(rb"passphrase[^\r\n]*: ?$", seen):
            os.write(fd, password + b"\n")
            seen = b""
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


def read_password():
    text = unicodedata.normalize("NFC", sys.stdin.buffer.read().decode().removesuffix("\n"))
    if not text or any(unicodedata.category(c) == "Cc" for c in text):
        raise Failure("the password contains characters that cannot be used")
    return text.encode()


def lock():
    password = read_password()
    subprocess.run(["age-keygen", "-o", "/secret/key"], check=True, stderr=subprocess.DEVNULL)
    if answer(["age", "-p", "-a", "-o", "/secret/key.age", "/secret/key"], password):
        raise Failure("could not lock the key")
    public = subprocess.run(["age-keygen", "-y", "/secret/key"], check=True, capture_output=True, text=True).stdout
    with open("/secret/key.age") as f:
        print(public + f.read(), end="")


def unlock():
    if answer(["age", "-d", "-o", "/secret/key", "/key.age"], read_password()):
        raise Failure("wrong password")
    with open("/secret/key") as f:
        print(next(line for line in f if line.startswith("AGE-SECRET-KEY-")), end="")


if __name__ == "__main__":
    try:
        {"pack": pack, "unpack": unpack, "lock": lock, "unlock": unlock}[sys.argv[1]]()
    except (Failure, sqlite3.Error, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
