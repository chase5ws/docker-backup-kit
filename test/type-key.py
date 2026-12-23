import os, pty, re, select, sys, time

right = sys.argv[1] == "right"
pid, fd = pty.fork()
if pid == 0:
    os.execv("/bin/bash", ["bash", sys.argv[2], "key", "new"])
seen, step, at, key, end = "", 0, 0, "", time.time() + 40
while time.time() < end:
    try:
        if select.select([fd], [], [], 1)[0]:
            seen += os.read(fd, 4096).decode(errors="ignore")
    except OSError:
        break
    found = re.search(r"AGE-SECRET-KEY-1[A-Z0-9]+", seen)
    if step == 0 and found and "paste it back" in seen:
        key, step = found[0], 1
        os.write(fd, b"\n")
    elif step == 1 and "(hidden)" in seen:
        time.sleep(0.3)
        at, step = len(seen), 2
        os.write(fd, (key if right else key[:-1] + "Q").encode() + b"\n")
code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
if step != 2 or "\033[3J" not in seen or "AGE-SECRET" in seen[at:]:
    sys.exit("unexpected key flow")
sys.exit(code)
