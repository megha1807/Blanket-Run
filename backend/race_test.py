"""Two logged-in volunteers claim the same bundle at the same moment.

Start the API (and run `python seed.py --reset` once so the demo accounts exist),
then run `python race_test.py`. It picks a free bundle itself. Expect one 200 and one 409.
"""
import json
import threading
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:3000"
PASSWORD = "winter2026"


def post(path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def first_claimable():
    """Find a bundle that is still available and has a nearby shelter that needs it."""
    with urllib.request.urlopen(BASE + "/overview") as resp:
        overview = json.loads(resp.read())
    for point in overview["collectionPoints"]:
        for bundle in point["bundles"]:
            if bundle["suggestedRequestIds"]:
                return bundle["bundleId"], bundle["suggestedRequestIds"][0]
    raise SystemExit("No claimable bundle left. Run: python seed.py --reset")


def token_for(email):
    status, body = post("/auth/login", {"email": email, "password": PASSWORD})
    if status != 200:
        raise SystemExit(f"Could not log in {email}: {body}. Did you run: python seed.py --reset ?")
    return body["token"]


if __name__ == "__main__":
    bundle_id, request_id = first_claimable()
    print("Both volunteers will claim bundle", bundle_id)
    tokens = {"Asha": token_for("asha@demo.test"), "Ravi": token_for("ravi@demo.test")}
    barrier = threading.Barrier(2)
    results = {}

    def claim(name):
        barrier.wait()  # both threads fire at the same moment
        results[name] = post("/claim", {"bundleId": bundle_id, "requestId": request_id}, tokens[name])

    threads = [threading.Thread(target=claim, args=(n,)) for n in tokens]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(results)
    codes = sorted(code for code, _ in results.values())
    if codes == [200, 409]:
        print("OK: one winner, one 409")
    elif codes == [409, 409]:
        print("Both got 409: the bundle was already claimed. Run `python seed.py --reset` and try again.")
    else:
        print("UNEXPECTED RESULT:", codes)
