import os, pty, select, sys, time

password = open(sys.argv[1]).read().rstrip("\n")
steps = [("Password (hidden): ", "short"), ("Password (hidden): ", password), ("again to confirm: ", password + "x"),
         ("Password (hidden): ", password), ("again to confirm: ", password)]
pid, fd = pty.fork()
if pid == 0:
    os.execv("/bin/bash", ["bash", sys.argv[2], "password"])
seen, at, end = b"", 0, time.time() + 60
while time.time() < end:
    try:
        if select.select([fd], [], [], 1)[0]:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            seen += chunk
    except OSError:
        break
    if steps and steps[0][0].encode() in seen[at:]:
        time.sleep(0.3)
        at = len(seen)
        os.write(fd, steps.pop(0)[1].encode() + b"\n")
else:
    os.kill(pid, 9)
code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
text = seen.decode(errors="ignore")
if steps or password in text or "Too short" not in text or "do not match" not in text:
    sys.exit("unexpected password flow")
sys.exit(code)
