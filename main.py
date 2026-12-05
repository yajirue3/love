import json
import os
import random
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
POSTS_FILE = os.path.join(BASE_DIR, "posts.json")
JST = timezone(timedelta(hours=9))

# Vercel / Upstash Redis の環境変数を取得
REDIS_URL = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
REDIS_TOKEN = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
REDIS_KEY = "confess_posts"


def load_templates():
    """iloveyou-v2.json または iloveyou.json からテンプレートを読み込む"""
    for filename in ("iloveyou-v2.json", "iloveyou.json"):
        path = os.path.join(BASE_DIR, filename)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("templates", [])
    raise FileNotFoundError(
        "テンプレートファイル (iloveyou-v2.json または iloveyou.json) が見つかりません。"
    )


def redis_command(*args):
    """Upstash Redis REST API を呼び出す"""
    req = urllib.request.Request(
        REDIS_URL,
        data=json.dumps(list(args)).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {REDIS_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as res:
        return json.loads(res.read().decode("utf-8")).get("result")


def load_posts():
    """保存されている告白一覧を読み込む"""
    if REDIS_URL and REDIS_TOKEN:
        raw = redis_command("GET", REDIS_KEY)
        if not raw:
            return []
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return []

    # ローカル開発用フォールバック
    if not os.path.exists(POSTS_FILE):
        return []
    try:
        with open(POSTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def save_posts(posts):
    """告白一覧を保存する"""
    if REDIS_URL and REDIS_TOKEN:
        redis_command("SET", REDIS_KEY, json.dumps(posts, ensure_ascii=False))
        return

    # ローカル開発用フォールバック
    with open(POSTS_FILE, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)


TEMPLATES = load_templates()


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/posts", methods=["GET"])
def get_posts():
    posts = load_posts()
    return jsonify(posts)


@app.route("/api/confess", methods=["POST"])
def create_confession():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()

    if not name:
        return jsonify({"error": "相手の名前を入力してください。"}), 400
    if len(name) > 30:
        return jsonify({"error": "名前は30文字以内で入力してください。"}), 400

    chosen = random.choice(TEMPLATES)
    message = chosen["template"].replace("{name}", name)

    new_post = {
        "id": str(uuid.uuid4())[:8],
        "target_name": name,
        "message": message,
        "created_at": datetime.now(JST).strftime("%Y/%m/%d %H:%M"),
        "reactions": {
            "chill": 0,   # 鳥肌
            "creep": 0,   # ドン引き
            "heart": 0    # 応援
        }
    }

    posts = load_posts()
    posts.insert(0, new_post)
    save_posts(posts)

    return jsonify(new_post), 201


@app.route("/api/react/<post_id>", methods=["POST"])
def add_reaction(post_id):
    data = request.get_json(silent=True) or {}
    reaction_type = data.get("type")

    if reaction_type not in ("chill", "creep", "heart"):
        return jsonify({"error": "無効なリアクションです。"}), 400

    posts = load_posts()
    for post in posts:
        if post["id"] == post_id:
            post["reactions"][reaction_type] += 1
            save_posts(posts)
            return jsonify(post["reactions"])

    return jsonify({"error": "投稿が見つかりません。"}), 404


if __name__ == "__main__":
    print(f"テンプレートを {len(TEMPLATES)} 件読み込みました。")
    print("http://127.0.0.1:5000 で起動します...")
    app.run(debug=True, host="127.0.0.1", port=5000)
