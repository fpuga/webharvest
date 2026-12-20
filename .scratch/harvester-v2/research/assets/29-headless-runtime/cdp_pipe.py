"""Prototype: Chrome over --remote-debugging-pipe, stdlib only."""
import json, os, subprocess, sys, tempfile, time, select

CHROME = "/usr/bin/google-chrome"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"

class Pipe:
    def __init__(self):
        # Chrome reads commands on fd 3 and writes on fd 4.
        import fcntl
        def high(fd):
            new = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10); os.close(fd); return new
        cmd_r, self.cmd_w = map(high, os.pipe())
        self.res_r, res_w = map(high, os.pipe())
        os.set_inheritable(cmd_r, True); os.set_inheritable(res_w, True)
        self.profile = tempfile.mkdtemp()
        args = [CHROME, "--headless", "--remote-debugging-pipe", "--no-first-run",
             "--no-default-browser-check", f"--user-data-dir={self.profile}", "about:blank"]
        self.proc = subprocess.Popen(
            ["/bin/bash", "-c", f'exec "$@" 3<&{cmd_r} 4>&{res_w} {cmd_r}<&- {res_w}>&-', "sh", *args],
            pass_fds=(cmd_r, res_w), stdout=subprocess.DEVNULL, stderr=open("chrome_err.txt","w"))
        os.close(cmd_r); os.close(res_w)
        self.buf = b""; self.next_id = 0; self.events = []

    def send(self, method, params=None, session=None):
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params or {}}
        if session: msg["sessionId"] = session
        os.write(self.cmd_w, json.dumps(msg).encode() + b"\0")
        return self.next_id

    def read(self, deadline):
        while b"\0" not in self.buf:
            left = deadline - time.monotonic()
            if left <= 0: raise TimeoutError
            r, _, _ = select.select([self.res_r], [], [], left)
            if not r: raise TimeoutError
            chunk = os.read(self.res_r, 65536)
            if not chunk: raise EOFError
            self.buf += chunk
        raw, self.buf = self.buf.split(b"\0", 1)
        return json.loads(raw)

    def call(self, method, params=None, session=None, deadline=None):
        i = self.send(method, params, session)
        deadline = deadline or time.monotonic() + 10
        while True:
            m = self.read(deadline)
            if m.get("id") == i:
                if "error" in m: raise RuntimeError(m["error"])
                return m["result"]
            self.events.append(m)

def render(url, budget=45):
    t0 = time.monotonic()
    p = Pipe()
    started = time.monotonic()
    tid = p.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    sid = p.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
    p.call("Network.enable", session=sid)
    p.call("Page.enable", session=sid)
    p.call("Network.setUserAgentOverride", {"userAgent": UA}, session=sid)
    deadline = time.monotonic() + budget
    nav = p.call("Page.navigate", {"url": url}, session=sid)
    if nav.get("errorText"):
        print("NAV ERROR", nav["errorText"]); p.proc.kill(); return
    loader = nav.get("loaderId"); status = None; final = None
    inflight = set(); last_net = time.monotonic(); loaded = False
    def handle(m):
        nonlocal status, final, last_net, loaded
        meth = m.get("method"); prm = m.get("params", {})
        if meth == "Network.responseReceived" and prm.get("type") == "Document" and prm.get("loaderId") == loader:
            status = prm["response"]["status"]; final = prm["response"]["url"]; 
        if meth == "Network.requestWillBeSent": inflight.add(prm["requestId"]); last_net = time.monotonic()
        if meth in ("Network.loadingFinished", "Network.loadingFailed"): inflight.discard(prm["requestId"]); last_net = time.monotonic()
        if meth == "Page.loadEventFired": loaded = True; print(f"load at {time.monotonic()-started:.2f}s")
    for m in p.events: handle(m)
    waited = "timeout"
    try:
        while True:
            now = time.monotonic()
            if loaded and not inflight and now - last_net >= 0.5:
                waited = "network idle 500 ms"; break
            try: m = p.read(min(deadline, now + 0.1))
            except TimeoutError:
                if time.monotonic() >= deadline: break
                continue
            handle(m)
    except Exception as e: print("ERR", e)
    html = p.call("Runtime.evaluate", {"expression": "document.documentElement.outerHTML", "returnByValue": True}, session=sid)["result"]["value"]
    print(f"status={status} final={final} waited={waited} start={started-t0:.2f}s total={time.monotonic()-t0:.2f}s")
    print(html[:200])
    p.call("Browser.close"); p.proc.wait(5)

if __name__ == "__main__":
    render(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 45)
