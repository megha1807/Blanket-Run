import json
import threading
import urllib.error
import urllib.request

URL = "http://127.0.0.1:3000/claim"
barrier = threading.Barrier(2)
results = {}


def claim(name):
    body = json.dumps({"bundleId": "b02", "volunteer": name, "requestId": "r1"}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    barrier.wait()  # both threads fire at the same moment
    try:
        with urllib.request.urlopen(req) as resp:
            results[name] = (resp.status, resp.read().decode())
    except urllib.error.HTTPError as e:
        results[name] = (e.code, e.read().decode())


if __name__ == "__main__":
    threads = [threading.Thread(target=claim, args=(n,)) for n in ("Asha", "Ravi")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(results)
