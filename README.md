<p align="center">
  <img src="docs/banner.svg" alt="A sweater, a muffler, a blanket and a jacket" width="480">
</p>

<h1 align="center">Blanket Run</h1>

<p align="center">Turn a pile of donated blankets and jackets into useful deliveries.</p>

Built solo by Megha ([@megha1807](https://github.com/megha1807)) for the WeMakeDevs x AWS Winter Hacks (17 to 20 December 2026).

**Demo video:** PASTE-YOUTUBE-LINK-HERE

## The problem

When winter hits, donated blankets and jackets pile up at collection points while shelters nearby run short. Volunteers want to help, but two things go wrong. Two volunteers claim the same bundle and one drives for nothing. Or a shelter's need changes while a volunteer is already on the road.

Blanket Run shows what each collection point has, what nearby shelters have asked for, and which pickups volunteers have claimed. It keeps stock accurate even when two people click at the same moment or a shelter changes its request mid-route.

## Who it is for

| User | What they do |
| --- | --- |
| Volunteers | See bundles, claim one for a nearby shelter, redirect it if plans change, mark it delivered |
| Shelters | Post what they need, change the number, or say it is no longer needed |
| Collection point coordinators | List a new bundle of stock |

There is no login. A volunteer types a name once and the page remembers it.

## Screenshots

| Home | Volunteer |
| --- | --- |
| ![Home](docs/screenshots/home.png) | ![Volunteer view](docs/screenshots/volunteer.png) |

| Shelter | Needs review |
| --- | --- |
| ![Shelter view](docs/screenshots/shelter.png) | ![A pickup flagged for review](docs/screenshots/needs-review.png) |

## How the hard parts are solved

1. **Two volunteers claim the same bundle.** A normal "read the status, then write it" approach lets both win. Instead, claiming is one DynamoDB `update_item` with a condition, so the check and the write happen as a single atomic step:

   ```python
   table.update_item(
       Key={"bundleId": bundle_id},
       UpdateExpression="SET #s = :claimed, claimedBy = :v, requestId = :r, needsReview = :f",
       ConditionExpression="#s = :available",  # only if still available
       ...
   )
   ```

   If the bundle is already taken, DynamoDB raises `ConditionalCheckFailedException` and the API answers HTTP `409`. The same condition also stops a claim on a bundle that does not exist. `backend/race_test.py` fires two claims at the same moment against the running API, and every run ends with exactly one `200` and one `409`.

2. **A shelter's need changes mid-route.** When a request changes (or is marked no longer needed), the app finds every claimed bundle heading to that shelter through a secondary index (`requestId-index`) and flags it `Needs review`. The shelter view also shows when more is already on its way than is now needed. The volunteer can redirect the bundle to another shelter that still needs it, or deliver it. Only the volunteer who claimed a bundle can redirect or deliver it, and the database enforces that with a second condition (`claimedBy = :v`).

3. **Stock cannot drift.** Stock is never stored as a counter. It is calculated on every request by adding up the bundles whose status is still `available`, so a successful claim removes a bundle from the total automatically. Coverage for each shelter counts `claimed` and `delivered` bundles, so the number does not drop when a pickup is completed.

4. **Nearby shelters.** Every bundle and request has an `area`. For each available bundle, the backend suggests only the shelters in the same area that still need that item, and the page offers just those in the Claim dropdown.

## Architecture

```mermaid
flowchart LR
  B["Browser<br/>HTML, CSS and JavaScript"] -->|"JSON over HTTP"| A["AWS SAM local API<br/>127.0.0.1:3000"]
  A --> L["AWS Lambda handler<br/>backend/app.py"]
  L --> D[("DynamoDB Local<br/>Bundles and Requests tables")]
```

- The page (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`) refreshes every few seconds, so a claim in one window shows up in another.
- `backend/app.py` is a Lambda handler. It validates the request, calls the matching function in `backend/bundles.py`, and maps results to HTTP status codes.
- `backend/bundles.py` holds all the business logic, written against `boto3`.
- Two DynamoDB tables: `Bundles` (key `bundleId`, with secondary index `requestId-index` on `requestId`) and `Requests` (key `requestId`).

## Where AWS fits

- **AWS SAM CLI** reads `template.yaml` and runs the Lambda function locally in a Lambda-compatible container.
- **AWS Lambda programming model.** The backend is a Lambda handler that uses `boto3`.
- **DynamoDB** (running as AWS's own DynamoDB Local emulator) stores the data and provides the conditional writes and the secondary index the design depends on.

**What is not done:** the project runs locally and is not deployed to a real AWS account. `template.yaml` is set up for local runs. Deploying it would need table definitions, IAM permissions for the function, and removal of the fake local credentials.

## API

All responses are JSON. Errors look like `{"ok": false, "error": "already_claimed"}`.

| Method and path | Body | Result |
| --- | --- | --- |
| `GET /overview` | none | Collection points with stock, shelter requests with coverage, all claims, and the allowed items and areas |
| `POST /claim` | `bundleId`, `volunteer`, `requestId` | `200`, `404` unknown bundle or request, `409` already claimed |
| `POST /redirect` | `bundleId`, `volunteer`, `requestId` | `200`, `403` not your bundle, `404`, `409` not claimed |
| `POST /delivered` | `bundleId`, `volunteer` | `200`, `403` not your bundle, `404`, `409` not claimed |
| `POST /request/update` | `requestId`, `quantityNeeded` | `200` with the number of pickups flagged, `404` |
| `POST /bundle/add` | `collectionPoint`, `area`, `itemType`, `quantity` | `200` with the new `bundleId`, `400` invalid input |
| `POST /request/add` | `shelterName`, `area`, `itemType`, `quantity` | `200` with the new `requestId`, `400` invalid input |

Item types, areas, and quantities are checked on the server: items must be `blankets` or `jackets`, areas must be one of the listed areas, quantity must be a whole number from `1` to `1000`, and names must be `1` to `60` characters.

## Tests

There are **38 automated tests** (`pytest`, with `moto` standing in for DynamoDB). They cover the claim condition, owner-only redirect and delivery, needs-review flagging, the stock and coverage maths, validation of every form field, and the API routes and status codes. Several were checked by deliberately removing a condition and confirming a test failed.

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

# 2. Python setup, tables and demo data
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

Open `http://localhost:5500`. The credentials above are fake on purpose; DynamoDB Local needs some value but does not check it. DynamoDB Local forgets its data when the container stops, so run `python create_tables.py` and `python seed.py --reset` after every container restart. `python seed.py --reset` also restores the clean demo data at any time.

To see the double-claim protection yourself, run `python race_test.py` from `backend` (with the API running) and watch one request win (`200`) and one get a `409`.

## Project structure

```text
Blanket-Run/
  LICENSE                MIT licence
  README.md              project overview and setup guide
  template.yaml          AWS SAM template for the local API
  env.json               points the local Lambda at DynamoDB Local
  backend/
    app.py               Lambda handler: routes, validation, HTTP status codes
    bundles.py           business logic (claim, redirect, deliver, overview, add)
    seed.py              demo data, with a --reset option
    create_tables.py     creates the two tables on DynamoDB Local
    race_test.py         two simultaneous claims against the running API
    requirements.txt     Python dependencies (boto3, moto, pytest)
    conftest.py          shared moto DynamoDB fixture for pytest
    test_*.py            automated tests (38 total)
  frontend/
    index.html           page structure and navigation
    styles.css           layout, colours and responsive styles
    app.js               API calls, views, icons and user actions
  docs/
    screenshots/         images used in this README
```

## Known limitations

- No login. A volunteer's identity is the name they type, and anyone who can reach the API can call it.
- Runs locally only; it is not deployed to AWS.
- Items (`blankets` and `jackets`) and areas (`Ratanada`, `Paota`, `Sardarpura`) are fixed lists in `backend/bundles.py`.
- The overview reads whole tables, which is fine at demo size but would need queries at scale.
- Bundles cannot be deleted from the app, and "no longer needed" sets a request's need to zero.
- The page expects the API at `http://127.0.0.1:3000`.

## AI tools used

Parts of this project were written with AI assistance, as the hackathon rules ask me to disclose:

- **Claude (Anthropic):** design discussion, code, tests, and README draft
- **Antigravity (Google DeepMind, Gemini models):** coding assistant used to create files, run tests and experiments, capture screenshots, verify flows in the browser, and manage Git commits

I reviewed, ran, and tested all of the code, and checked key behaviours by deliberately breaking them to see the tests fail.

## Credits and licences

Nothing is copied from templates or other projects. The illustrations (blanket, jacket, muffler, and sweater) are drawn as inline SVG in `frontend/app.js`. The page uses system fonts and loads nothing from the internet.

| Component | Licence |
| --- | --- |
| `boto3` and `botocore` | Apache 2.0 |
| `moto` (test-only) | Apache 2.0 |
| `pytest` (test-only) | MIT |
| AWS SAM CLI | Apache 2.0 |
| DynamoDB Local | Provided by AWS, used as published |

This project is released under the MIT licence (see [LICENSE](LICENSE)).
