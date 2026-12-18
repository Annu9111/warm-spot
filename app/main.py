import re
import uuid
from datetime import datetime, timezone
from typing import Optional

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

REGION = "ap-southeast-2"
TABLE = "WarmSpotNeeds"

app = FastAPI(title="Warm Spot")
table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE)


class MessageIn(BaseModel):
    text: str


class ClaimIn(BaseModel):
    volunteer: str


def extract(text: str) -> dict:
    t = text.lower()
    people = 1
    m = re.search(r"(\d+)\s*(families|family|people|persons|kids|children|elderly)", t)
    if m:
        people = int(m.group(1))
    items = [w for w in ["blanket", "jacket", "sweater", "shawl", "socks", "cap"] if w in t]
    urgent = any(w in t for w in ["urgent", "tonight", "emergency", "freezing", "elderly", "child", "baby"])
    loc = re.search(r"(?:near|at|in)\s+([A-Za-z0-9 ]+?)(?:[,.]|\s+(?:no|need|have|and)\b|$)", text, re.I)
    return {
        "location": loc.group(1).strip().title() if loc else "Unknown",
        "people": people,
        "items": items or ["blanket"],
        "urgency": "high" if urgent else "normal",
    }


@app.get("/health")
def health():
    return {"status": "ok", "app": "warm-spot"}


@app.post("/needs")
def add_need(msg: MessageIn):
    if not msg.text.strip():
        raise HTTPException(400, "Message is empty")
    need = {
        "id": str(uuid.uuid4()),
        "raw": msg.text.strip(),
        "status": "open",
        "created": datetime.now(timezone.utc).isoformat(),
        **extract(msg.text),
    }
    table.put_item(Item=need)
    return need


@app.get("/needs")
def list_needs():
    items = table.scan()["Items"]
    items.sort(key=lambda x: (x["status"] == "delivered", x["urgency"] != "high", x["created"]))
    return items


@app.post("/needs/{need_id}/claim")
def claim(need_id: str, body: ClaimIn):
    try:
        res = table.update_item(
            Key={"id": need_id},
            UpdateExpression="SET #s = :claimed, claimed_by = :v",
            ConditionExpression=Attr("status").eq("open"),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":claimed": "claimed", ":v": body.volunteer},
            ReturnValues="ALL_NEW",
        )
        return res["Attributes"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(409, "Someone already claimed this")
        raise


@app.post("/needs/{need_id}/deliver")
def deliver(need_id: str):
    try:
        res = table.update_item(
            Key={"id": need_id},
            UpdateExpression="SET #s = :d",
            ConditionExpression=Attr("status").eq("claimed"),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":d": "delivered"},
            ReturnValues="ALL_NEW",
        )
        return res["Attributes"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(409, "Only a claimed need can be delivered")
        raise


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def home():
    return FileResponse("static/index.html")