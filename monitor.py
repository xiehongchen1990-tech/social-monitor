
import os
import json
import re
import html
import requests
from pathlib import Path

WEIBO_ACCOUNTS = [
    ("1291747473", "毅马骋河"),
    ("2535898204", "微博博主 2535898204"),
    ("1975109724", "微博博主 1975109724"),
    ("2136367523", "微博博主 2136367523"),
    ("1401527553", "微博博主 1401527553"),
]
XUEQIU_UID = "4933608730"

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

STATE_FILE = Path("state.json")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
}

def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    return value.strip()

def send_telegram(message):
    max_length = 3500

    parts = [
        message[i:i + max_length]
        for i in range(0, len(message), max_length)
    ]

    for index, part in enumerate(parts):
        if len(parts) > 1:
            part = f"（第 {index + 1}/{len(parts)} 部分）\n\n" + part

        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={
                "chat_id": CHAT_ID,
                "text": part,
                "disable_web_page_preview": True
            },
            timeout=20
        )
        r.raise_for_status()


def get_weibo(uid):
    s = requests.Session()
    s.headers.update({
        **HEADERS,
        "Referer": "https://m.weibo.cn/"
    })

    s.post(
        "https://visitor.passport.weibo.cn/visitor/genvisitor2",
        data={"cb": "visitor_gray_callback", "tid": "", "from": "weibo"},
        headers={"Referer": "https://visitor.passport.weibo.cn/visitor/visitor"},
        timeout=20
    )

    r = s.get(
        "https://m.weibo.cn/api/container/getIndex",
        params={
            "type": "uid",
            "value": uid,
            "containerid": "107603" + uid
        },
        headers={"X-Requested-With": "XMLHttpRequest"},
        timeout=20
    )
    r.raise_for_status()
    data = r.json()

    if data.get("ok") != 1:
        raise Exception("微博接口暂时不可用")

    posts = []

    for card in data.get("data", {}).get("cards", []):
        m = card.get("mblog")
        if not m:
            continue

        post_id = str(m.get("id") or m.get("idstr") or "")
        if not post_id:
            continue

        post_text = m.get("text", "")

        # 如果是长微博，额外获取全文
        if m.get("isLongText"):
            try:
                long_r = s.get(
                    "https://m.weibo.cn/statuses/longText",
                    params={"id": post_id},
                    headers={"X-Requested-With": "XMLHttpRequest"},
                    timeout=20
                )
                long_r.raise_for_status()
                long_data = long_r.json()
                post_text = long_data.get("data", {}).get("longTextContent") or post_text
            except Exception as e:
                print(f"微博长文获取失败 {post_id}：{e}")

        posts.append({
            "id": post_id,
            "text": clean_text(post_text),
            "time": str(m.get("created_at", "")),
            "url": f"https://m.weibo.cn/detail/{post_id}"
        })

    return posts


def get_xueqiu():
    s = requests.Session()
    s.headers.update({
        **HEADERS,
        "Referer": "https://xueqiu.com/"
    })
    s.get("https://xueqiu.com/", timeout=20)

    r = s.get(
        "https://xueqiu.com/v4/statuses/user_timeline.json",
        params={
            "user_id": XUEQIU_UID,
            "page": 1,
            "type": 0
        },
        timeout=20
    )
    r.raise_for_status()
    data = r.json()

    statuses = data.get("statuses", [])
    if not isinstance(statuses, list):
        raise Exception("雪球返回格式异常")

    posts = []
    for item in statuses:
        post_id = str(item.get("id") or "")
        if not post_id:
            continue

        content = item.get("text") or item.get("description") or item.get("title") or ""
        user_id = item.get("user_id") or XUEQIU_UID

        posts.append({
            "id": post_id,
            "text": clean_text(content),
            "time": str(item.get("created_at", "")),
            "url": f"https://xueqiu.com/{user_id}/{post_id}"
        })

    if not posts:
        raise Exception("雪球暂时没有返回动态")

    return posts

def main():
    if STATE_FILE.exists():
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    else:
        state = {}

    sources = [
    ("weibo", "微博 · 毅马骋河", lambda: get_weibo("1291747473")),
    ("weibo_2535898204", "微博 · 2535898204", lambda: get_weibo("2535898204")),
    ("weibo_1975109724", "微博 · 1975109724", lambda: get_weibo("1975109724")),
    ("weibo_2136367523", "微博 · 2136367523", lambda: get_weibo("2136367523")),
    ("weibo_1401527553", "微博 · 1401527553", lambda: get_weibo("1401527553")),
    ("xueqiu", "雪球 · 巷陌Leon", get_xueqiu)
]

    for key, title, fetch in sources:
        try:
            posts = fetch()
            old_ids = state.get(key)

            current_ids = [p["id"] for p in posts]

            # 第一次运行只建立基准，不推送旧帖
            if old_ids is None:
                state[key] = current_ids[:300]
                print(f"{title}：已建立初始记录，共 {len(current_ids)} 条")
                continue

            known = set(old_ids)
            new_posts = [p for p in posts if p["id"] not in known]

            # 从旧到新发送
            for post in reversed(new_posts):
                message = (
                    f"📢 {title}：发现新动态\n\n"
                    f"{post['text'] or '（没有可读取的文字内容）'}\n\n"
                    f"发布时间：{post['time']}\n"
                    f"原帖：{post['url']}"
                )
                send_telegram(message)
                print(f"{title}：已推送 {post['id']}")

            state[key] = list(dict.fromkeys(current_ids + old_ids))[:300]

            if not new_posts:
                print(f"{title}：没有新动态")

        except Exception as e:
            print(f"{title}：检查失败：{e}")

    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

if __name__ == "__main__":
    main()
