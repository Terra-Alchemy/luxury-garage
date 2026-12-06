import json, os, socket, sys
def send(cmd, params=None, timeout=180):
    s = socket.create_connection(("127.0.0.1", 9876), timeout=timeout)
    s.sendall(json.dumps({"type": cmd, "params": params or {}}).encode())
    buf = b""
    while True:
        chunk = s.recv(65536)
        if not chunk: break
        buf += chunk
        try: return json.loads(buf.decode())
        except json.JSONDecodeError: continue
    return json.loads(buf.decode())
if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "code":
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = send("execute_code", {"code": f"ROOT = {root!r}\n" + open(sys.argv[2], encoding="utf-8").read()})
    elif cmd == "shot":
        r = send("get_viewport_screenshot", {"filepath": sys.argv[2], "max_size": int(sys.argv[3]) if len(sys.argv) > 3 else 1400})
    else:
        r = send(cmd)
    print(json.dumps(r, indent=1)[:4000])
