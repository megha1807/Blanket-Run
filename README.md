# Blanket Run

Turn a pile of donated blankets and jackets into useful deliveries.

Built solo by Megha ([@megha1807](https://github.com/megha1807)) for the WeMakeDevs x AWS Winter Hacks (17 to 20 December 2026).

**Demo video:** https://www.youtube.com/watch?v=0rym4_2K6FA

## The problem

When winter hits, donated blankets and jackets pile up at collection points while shelters nearby run short. Volunteers want to help, but two things go wrong. Two volunteers claim the same bundle and one drives for nothing. Or a shelter's need changes while a volunteer is already on the road.

Blanket Run shows what each collection point has, what nearby shelters have asked for, and which pickups volunteers have claimed. It keeps stock accurate even when two people click at the same moment or a shelter changes its request mid-route.

## Who it is for

| User | What they do |
| --- | --- |
| Donors | List a new bundle of blankets or jackets at a collection point, and follow what happens to it |
| Volunteers | See bundles, claim one for a nearby shelter, redirect it if plans change, mark it delivered |
| Shelters | Post what they need, change the number, or say it is no longer needed (only for their own requests) |

Anyone can view live numbers and collection points without logging in. Sign-up and login with email, password, and role enforce who can perform each action, with sessions kept per browser tab so two tabs can act as two different people.

## Screenshots

| Home | Volunteer |
| --- | --- |
| ![Home](docs/screenshots/home.png) | ![Volunteer view](docs/screenshots/volunteer.png) |

| Shelter | Needs review |
| --- | --- |
| ![Shelter view](docs/screenshots/shelter.png) | ![A pickup flagged for review](docs/screenshots/needs-review.png) |

## Features

- **Live landing page.** Four live counters (items waiting, on the way, delivered, still needed), a how-it-works section and photos.
- **Three account types.** Sign up and log in as a donor, volunteer or shelter. Passwords are stored as salted PBKDF2-SHA256 hashes, and a login returns an HMAC-SHA256 signed token. The server checks the account type on every action.
- **Donors** list bundles of blankets or jackets with an area and a quantity, and see their own donation history: waiting, on the way, or delivered.
- **Volunteers** see every collection point and, for each bundle, only the nearby shelters (same area) that still need that item. They claim a bundle, redirect it, and mark it delivered. A claim is one atomic database write, so a second volunteer gets HTTP 409. A banner tells them when one of their pickups needs review.
- **Shelters** post a request, change the number, or mark it no longer needed, and see how much is covered and which pickups are on the way. A shelter can only change its own requests.
- **Needs review.** When a shelter changes its need, pickups already claimed for it are flagged so the volunteer can redirect or deliver them.
- **Area filter** on the volunteer, shelter and donor pages.
- **Stale claim release.** `backend/release_expired.py` puts claims that were never delivered (3 hours by default) back on the available list. It is written as a Lambda handler for a scheduled run, but nothing schedules it in this local setup: run it by hand with `python release_expired.py`.
- **Auto-refresh.** Lists refresh every four seconds, and a list is not redrawn while you are choosing from it.
- **Per-tab sessions,** so two browser tabs can act as two different people.
- **Server-side validation** of every form field, 73 automated tests, and a concurrent-claim test.

## How the hard parts are solved

1. **Two volunteers claim the same bundle.** A normal "read the status, then write it" approach lets both win. Instead, claiming is one DynamoDB `update_item` with a condition, so the check and the write happen as a single atomic step:

   ```python
   table.update_item(
       Key={"bundleId": bundle_id},
       UpdateExpression="SET #s = :claimed, claimedBy = :v, requestId = :r, needsReview = :f, claimedAt = :t",
       ConditionExpression="#s = :available",  # only if still available
       ...
   )
   ```

   If the bundle is already taken, DynamoDB raises `ConditionalCheckFailedException` and the API answers HTTP `409`. The same condition also stops a claim on a bundle that does not exist. `backend/race_test.py` logs in as two volunteers and fires two claims at the same moment against the running API, and every run ends with exactly one `200` and one `409`.

2. **A shelter's need changes mid-route.** When a request changes (or is marked no longer needed), the app finds every claimed bundle heading to that shelter through a secondary index (`requestId-index`) and flags it `Needs review`. The shelter view also shows when more is already on its way than is now needed. The volunteer can redirect the bundle to another shelter that still needs it, or deliver it. Only the volunteer who claimed a bundle can redirect or deliver it, and the database enforces that with a second condition (`claimedBy = :v`), using the volunteer's handle from their verified login token rather than a name typed in the browser.

3. **Stock cannot drift.** Stock is never stored as a counter. It is calculated on every request by adding up the bundles whose status is still `available`, so a successful claim removes a bundle from the total automatically. Coverage for each shelter counts `claimed` and `delivered` bundles, so the number does not drop when a pickup is completed.

4. **Nearby shelters.** Every bundle and request has an `area`. For each available bundle, the backend suggests only the shelters in the same area that still need that item, and the page offers just those in the Claim dropdown.

5. **A claim that is never delivered.** Each claim records when it was made (`claimedAt`). `release_expired.py` finds claims older than the limit that are still only claimed, and puts them back on the available list with a conditional update, so it never touches a bundle that was delivered or re-claimed in the meantime.

## Architecture

```mermaid
flowchart LR
  B["Browser<br/>HTML, CSS and JavaScript"] -->|"JSON over HTTP"| A["AWS SAM local API<br/>127.0.0.1:3000"]
  A --> L["AWS Lambda handler<br/>backend/app.py"]
  L --> D[("DynamoDB Local<br/>Bundles, Requests and Users tables")]
```

- The page (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`) refreshes every few seconds, so a claim in one window shows up in another.
- `backend/app.py` is a Lambda handler. It verifies the bearer token and account role, validates the request, calls the matching function in `backend/bundles.py` or `backend/auth.py`, and maps results to HTTP status codes.
- `backend/auth.py` handles salted PBKDF2 password hashing, email/role validation, and HMAC-SHA256 signed tokens.
- `backend/bundles.py` holds all the inventory and request logic, written against `boto3`.
- Three DynamoDB tables: `Bundles` (key `bundleId`, with secondary index `requestId-index` on `requestId`), `Requests` (key `requestId`), and `Users` (key `email`).

## Where AWS fits

- **AWS SAM CLI** reads `template.yaml` and runs the Lambda function locally in a Lambda-compatible container.
- **AWS Lambda programming model.** The backend is a Lambda handler that uses `boto3`.
- **DynamoDB** (running as AWS's own DynamoDB Local emulator) stores the data and provides the conditional writes and the secondary index the design depends on.

**What is not done:** the project runs locally and is not deployed to a real AWS account. `template.yaml` is set up for local runs. Deploying it would need table definitions, IAM permissions for the function, a real `AUTH_SECRET`, and removal of the fake local credentials.

## API

All responses are JSON. Errors look like `{"ok": false, "error": "already_claimed"}`. Protected endpoints require an `Authorization: Bearer <token>` header from `/auth/login` or `/auth/signup` and return `401` (`login_required`) if missing/invalid or `403` (`wrong_role`) if the account has the wrong role.

| Method and path | Auth / Role | Body | Result |
| --- | --- | --- | --- |
| `POST /auth/signup` | Public | `name`, `email`, `password`, `role` (`donor`, `volunteer`, `shelter`) | `200` with `token` and `user`, `400` invalid input, `409` `email_taken` |
| `POST /auth/login` | Public | `email`, `password` | `200` with `token` and `user`, `401` `invalid_credentials` |
| `GET /auth/me` | Any logged-in user | none | `200` with `user`, `401` `login_required` |
| `GET /overview` | Public | none | Collection points with stock, shelter requests with coverage, all claims, and the allowed items and areas |
| `POST /claim` | `volunteer` | `bundleId`, `requestId` | `200`, `404` unknown bundle or request, `409` already claimed |
| `POST /redirect` | `volunteer` | `bundleId`, `requestId` | `200`, `403` not your bundle, `404`, `409` not claimed |
| `POST /delivered` | `volunteer` | `bundleId` | `200`, `403` not your bundle, `404`, `409` not claimed |
| `POST /request/update` | `shelter` | `requestId`, `quantityNeeded` | `200` with the number of pickups flagged, `403` `not_your_request` (another shelter's request), `404` |
| `POST /bundle/add` | `donor` | `collectionPoint`, `area`, `itemType`, `quantity` | `200` with the new `bundleId` (records the donor), `400` invalid input |
| `POST /request/add` | `shelter` | `shelterName`, `area`, `itemType`, `quantity` | `200` with the new `requestId` (records the owner), `400` invalid input |

Item types, areas, and quantities are checked on the server: items must be `blankets` or `jackets`, areas must be one of the listed areas, quantity must be a whole number from `1` to `1000`, and names must be `1` to `60` characters (`1` to `50` for user names, `8` to `100` for passwords).

## Tests

There are **73 automated tests** (`pytest`, with `moto` standing in for DynamoDB). They cover account signup/login, salted password hashing, signed token validation and expiry, role-based route authorization, the claim condition, owner-only redirect and delivery, needs-review flagging, ownership, donor history and stale-claim release, the stock and coverage maths, validation of every form field, and the API routes and status codes. Key protections were verified by deliberately breaking conditions/checks and confirming tests fail.

```powershell
cd backend
pytest
```

Run `pytest` in a shell where `DYNAMODB_ENDPOINT` is not set, so the tests use `moto` and not your local database.

## Run it yourself

You need Docker Desktop, the AWS SAM CLI, Python 3, and Git. These commands are for Windows PowerShell. On macOS or Linux, use `export NAME=value` for the environment variables and `source .venv/bin/activate` to activate the environment.

```powershell
git clone https://github.com/megha1807/Blanket-Run.git
cd Blanket-Run

# 1. Start DynamoDB Local
docker run --rm -d --name dynamodb-local -p 8000:8000 public.ecr.aws/aws-dynamodb-local/aws-dynamodb-local:latest

# 2. Python setup, tables (Bundles, Requests, Users) and demo data
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:DYNAMODB_ENDPOINT="http://localhost:8000"
$env:AWS_ACCESS_KEY_ID="test"
$env:AWS_SECRET_ACCESS_KEY="test"
python create_tables.py
python seed.py --reset
cd ..

# 3. Start the API (leave this window open; the first start downloads a Lambda image)
sam local start-api --env-vars env.json
```

In a second terminal, serve the page:

```powershell
cd frontend
python -m http.server 5500
```

Open `http://localhost:5500`. You can sign up for your own account or log in with the seeded demo accounts (all use password `winter2026`):

- Volunteers: `asha@demo.test`, `ravi@demo.test`
- Shelter: `shelter@demo.test`
- Donor: `donor@demo.test`

The AWS credentials above are fake on purpose; DynamoDB Local needs some value but does not check it. DynamoDB Local forgets its data when the container stops, so run `python create_tables.py` and `python seed.py --reset` after every container restart. `python seed.py --reset` also restores the clean demo data and demo accounts at any time.

To see the double-claim protection yourself, run `python race_test.py` from `backend` (with the API running) — it logs in as Asha and Ravi, fires both claims at the same moment, and prints one `200` and one `409`.

## Project structure

```text
Blanket-Run/
  LICENSE                MIT licence
  README.md              project overview and setup guide
  template.yaml          AWS SAM template for the local API
  env.json               points the local Lambda at DynamoDB Local
  backend/
    app.py               Lambda handler: auth, role checks, routes, HTTP status codes
    auth.py              signup, login, PBKDF2 password hashing, signed tokens
    bundles.py           business logic (claim, redirect, deliver, overview, add)
    seed.py              demo data and demo accounts, with a --reset option
    create_tables.py     creates Bundles, Requests, and Users tables on DynamoDB Local
    release_expired.py   releases claims that were never delivered
    race_test.py         two simultaneous authenticated claims against the running API
    requirements.txt     Python dependencies (boto3, moto, pytest)
    conftest.py          shared moto DynamoDB fixtures for pytest
    test_*.py            automated tests (73 total)
  frontend/
    index.html           page structure and navigation
    styles.css           layout, colours and responsive styles
    app.js               auth sessions, API calls, views, icons and user actions
    images/              AI-generated winter relief photos
  docs/
    screenshots/         images used in this README
```

## Next steps

- Filter collection points by city, and match by distance as well as area.
- Add urgency and a required-by date to shelter requests.
- Run the stale-claim release on a schedule (an EventBridge rule in a real deployment).
- Show pickups on a map, and send notifications when a need changes.
- Deploy to AWS with Cognito for login.

## Known limitations

- There is no email verification or password reset, and the demo password is in the repo.
- The token secret defaults to a placeholder, so set `AUTH_SECRET` to a long random value in any real deployment.
- Runs locally only; it is not deployed to AWS.
- Items (`blankets` and `jackets`) and areas (`Ratanada`, `Paota`, `Sardarpura`) are fixed lists in `backend/bundles.py`.
- The overview reads whole tables, which is fine at demo size but would need queries at scale.
- Bundles cannot be deleted from the app, and "no longer needed" sets a request's need to zero.
- The photos show North American autumn and winter scenes, while the seeded data uses Indian place names.
- The page expects the API at `http://127.0.0.1:3000`.

## AI tools used

Parts of this project were assisted by AI, as the hackathon rules ask me to disclose:

- Claude
- Gemini

I reviewed, ran, and tested all of the code, and checked key behaviours by deliberately breaking them to see the tests fail.

## Credits and licences

Nothing is copied from templates or other projects. The small item illustrations (blanket, jacket, muffler) are drawn as inline SVG in `frontend/app.js`. The five photographs in `frontend/images/` are AI-generated (created with Gemini) and do not depict real people or events. The page uses system fonts and loads nothing from external CDNs.

| Component | Licence |
| --- | --- |
| `boto3` and `botocore` | Apache 2.0 |
| `moto` (test-only) | Apache 2.0 |
| `pytest` (test-only) | MIT |
| AWS SAM CLI | Apache 2.0 |
| DynamoDB Local | Provided by AWS, used as published |

This project is released under the MIT licence (see [LICENSE](LICENSE)).
