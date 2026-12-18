# 🧣 Warm Spot

**Turn messy WhatsApp winter-drive messages into clear cards that volunteers can claim, so every blanket reaches someone who needs it tonight.**

Built solo for **AWS Winter Hacks 2026** (WeMakeDevs × AWS Builder Center) by [Annu Soni](https://github.com/Annu9111).

| | |
|---|---|
| 🌐 **Live app** | http://13.236.77.220:8000 |
| 🎥 **Demo video** | _add your video link here_ |
| 💻 **Code** | https://github.com/Annu9111/warm-spot |

![Warm Spot screenshot](docs/screenshot.png)

---

## 📌 The problem

Every winter, volunteer groups in India collect blankets, jackets and warm clothes through WhatsApp. The messages look like this:

> *"Station ke paas 4 log thand mein kaanp rahe hain, bachche bhi hain, kambal chahiye"*

These messages cause three problems:

1. **Needs get buried.** A request sent at 9 PM is lost under 200 new messages by 11 PM.
2. **Double effort.** Two volunteers go to the same place while another place gets nobody.
3. **No visibility.** Nobody can tell what is still open, who has taken it, or what has been delivered.

**Who it's for:** the volunteer coordinator of a local winter drive, and the volunteers who take the deliveries.

## ✅ What Warm Spot does

1. **Paste a message** in English, Hindi or Hinglish.
2. **Amazon Nova Lite on Bedrock** reads it and extracts the location, the number of people, the items needed and the urgency.
3. **A card appears.** Urgent needs (children, elderly, tonight) are red and sorted to the top.
4. **A volunteer claims it** with one click. Nobody else can claim the same card.
5. **Mark delivered** when done. Live counters show Open, Claimed and Delivered.
6. **Remove** a duplicate or wrong card with the ✕ button.

## 🏗️ Architecture

```mermaid
flowchart LR
    V["👤 Volunteer<br/>(browser)"] -->|HTTP :8000| EC2

    subgraph AWS["AWS · ap-southeast-2 (Sydney)"]
        EIP["Elastic IP<br/>13.236.77.220"] --> EC2
        EC2["Amazon EC2 · t3.micro<br/>FastAPI + Uvicorn<br/>(systemd service)"]
        ROLE["IAM role<br/>warm-spot-ec2-role"]
        BR["Amazon Bedrock<br/>Nova Lite"]
        DDB[("Amazon DynamoDB<br/>WarmSpotNeeds")]

        EC2 -. assumes .-> ROLE
        EC2 -->|"1. extract fields"| BR
        EC2 -->|"2. store / claim / deliver"| DDB
    end
```

### How a request flows

1. The browser sends the message to `POST /needs`.
2. FastAPI sends the text to **Bedrock (Nova Lite)** with a prompt that asks for strict JSON.
3. The structured card is saved in **DynamoDB**.
4. The page polls `GET /needs` every 10 seconds, so every volunteer sees the same live list.

### Safe claiming (the hard part)

When two volunteers press **Claim** at the same moment, only one may win. Warm Spot does not check the status in Python and then write. It asks DynamoDB to do both in a single atomic step with a **conditional write**:

```mermaid
sequenceDiagram
    participant A as Volunteer A
    participant B as Volunteer B
    participant API as FastAPI
    participant DB as DynamoDB

    A->>API: Claim card #7
    B->>API: Claim card #7
    API->>DB: UpdateItem SET status=claimed IF status = open
    DB-->>API: ✅ Success (A wins)
    API->>DB: UpdateItem SET status=claimed IF status = open
    DB-->>API: ❌ ConditionalCheckFailed
    API-->>B: 409 "Someone already claimed this"
```

The same pattern protects **deliver**, which only works on a card that is `claimed`.

## ☁️ AWS services used

| Service | What it does in Warm Spot |
|---|---|
| **Amazon Bedrock** (Nova Lite, `amazon.nova-lite-v1:0`) | Reads messy multilingual messages and returns structured JSON through the Converse API |
| **Amazon DynamoDB** (`WarmSpotNeeds`, on-demand) | Stores every need and enforces safe claiming with conditional writes |
| **Amazon EC2** (t3.micro, Ubuntu) | Runs the FastAPI app as a `systemd` service that survives reboots |
| **Elastic IP** | Gives the app a stable public address |
| **IAM role** (`warm-spot-ec2-role`) | Lets the server call DynamoDB and Bedrock with **no access keys stored anywhere** |
| **Security group** | Opens SSH (22) and the app port (8000) |
| **AWS Budgets** | A zero-spend budget alert, so a first AWS project can't produce a surprise bill |

### Why Nova Lite?

It is multilingual, fast and very cheap (about $0.063 per million input tokens and $0.252 per million output tokens in the Bedrock console). One message uses a few hundred tokens, so a thousand test messages cost only cents.

### Reliability: a fallback

If Bedrock fails (a timeout, a permission error or malformed output), a rule-based extractor takes over, so adding a need never breaks. Each card shows which one produced it: **✨ Nova Lite** or **rules**.

## 🧩 Data model

Each need is one item in DynamoDB (partition key `id`, a String):

| Field | Example | Meaning |
|---|---|---|
| `id` | `c03752a4-…` | UUID |
| `raw` | `"Station ke paas 4 log…"` | The original message |
| `location` | `Station` | Extracted place |
| `people` | `4` | How many people need help |
| `items` | `["blanket"]` | Items from blanket, jacket, sweater, shawl, socks, cap |
| `urgency` | `high` / `normal` | High if children, elderly, tonight, freezing or emergency |
| `status` | `open` → `claimed` → `delivered` | Lifecycle |
| `claimed_by` | `Riya` | Set when claimed |
| `source` | `bedrock` / `rules` | Which extractor produced it |
| `created` | ISO timestamp | Used for sorting and "2 min ago" |

## 🔌 API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/needs` | Body `{"text": "..."}`. Extracts and saves a need |
| `GET` | `/needs` | Lists needs (urgent first, delivered last) |
| `POST` | `/needs/{id}/claim` | Body `{"volunteer": "Riya"}`. Atomic. `409` if already taken |
| `POST` | `/needs/{id}/deliver` | Only works on a claimed need. `409` otherwise |
| `DELETE` | `/needs/{id}` | Removes a need. `404` if it is already gone |

Interactive docs are at `/docs` (Swagger UI).

## 📁 Project structure

```
warm-spot/
├── app/
│   ├── __init__.py
│   └── main.py          # FastAPI app: extraction, DynamoDB, endpoints
├── static/
│   └── index.html       # Single-page UI (no build step, no frameworks)
├── docs/
│   └── screenshot.png
├── requirements.txt
└── README.md
```

## 🚀 Run it yourself

### Prerequisites
- Python 3.9+
- An AWS account with **Amazon Bedrock access to Nova Lite** in your region
- AWS credentials on your machine (`aws configure`), or run on EC2 with an IAM role

### 1. Create the DynamoDB table

```bash
aws dynamodb create-table \
  --table-name WarmSpotNeeds \
  --attribute-definitions AttributeName=id,AttributeType=S \
  --key-schema AttributeName=id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region ap-southeast-2
```

### 2. Install and run

```bash
git clone https://github.com/Annu9111/warm-spot.git
cd warm-spot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. The region and model are set at the top of `app/main.py` (`REGION`, `MODEL_ID`).

## 🖥️ How I deployed it on AWS

1. **IAM role** `warm-spot-ec2-role` with DynamoDB and Bedrock permissions, attached to the instance as its instance profile.
2. **EC2** `t3.micro`, Ubuntu, in Sydney. Security group: SSH (22) and Custom TCP 8000.
3. **Elastic IP** associated with the instance so the link never changes.
4. On the server: install Python and git, clone the repo, create a venv, `pip install -r requirements.txt`.
5. **systemd service** so the app restarts on crash and on reboot:

```ini
# /etc/systemd/system/warmspot.service
[Unit]
Description=Warm Spot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/warm-spot
ExecStart=/home/ubuntu/warm-spot/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now warmspot
```

**Deploying an update:** `git pull && sudo systemctl restart warmspot`

## 🔐 Security notes

- **No credentials in code or in the repo.** The server uses an IAM role, so there are no access keys to leak.
- **The UI never injects HTML.** All text, including pasted messages, is rendered with `textContent`, so a malicious message can't run scripts.
- **Input is validated.** Empty messages are rejected, and model output is parsed and sanitised (urgency is forced to `high` or `normal`, items are capped).

**Known limitations (honest list):**
- The app is served over plain HTTP, which is fine for a hackathon demo, but a real deployment would use HTTPS (CloudFront or a load balancer with an ACM certificate).
- Anyone with the link can claim and delete. A real deployment needs coordinator logins (for example with Amazon Cognito).
- The IAM role uses the broad AWS-managed policies for speed. In production I would scope it to `dynamodb:*` on this one table and `bedrock:InvokeModel` on this one model.

## 💰 Cost

Everything here is pay-per-use or free-tier sized. DynamoDB is on-demand, Bedrock is billed per token, and a `t3.micro` is small. The only fixed cost is the public IPv4 address (EC2 and the Elastic IP). A zero-spend AWS Budget alerts me if costs appear.

## 🎓 What I learned (my first AWS project)

I had never used these AWS services before this hackathon. A few lessons:

- **IAM roles beat access keys.** I first tried IAM user keys, but a bad download left me with an empty key file. Switching to an EC2 role was simpler and safer, and there was nothing to leak.
- **Conditional writes solve race conditions.** Letting the database enforce "only if status is open" was far simpler than writing locking code.
- **Region discipline matters.** The EC2 instance, DynamoDB table and Bedrock call all live in `ap-southeast-2`. A table in another region just looks "missing".
- **Public IPs change on restart.** My IP changed after one reboot, so I attached an **Elastic IP**.
- **Always have a fallback for AI.** A model call can fail, so the rule-based extractor keeps the app working.
- **Run production apps as services.** `systemd` keeps the app alive after the terminal closes.

## 🗺️ What's next

- 📱 WhatsApp integration (via the WhatsApp Business API) so messages arrive automatically
- 🔑 Coordinator and volunteer logins with Amazon Cognito
- 🗺️ A map view of open needs
- 🔔 Notifications to nearby volunteers (Amazon SNS)
- 🔒 HTTPS with CloudFront
- 📊 A dashboard of needs met per area

## 🙏 Acknowledgements

Thanks to **WeMakeDevs** and **AWS Builder Center** for organising Winter Hacks 2026, and to every volunteer who keeps people warm in winter.

---

*Built with FastAPI · Amazon Bedrock · Amazon DynamoDB · Amazon EC2*
