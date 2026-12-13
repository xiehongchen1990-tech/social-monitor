
import os
import requests

WEIBO_UID = "1291747473"
XUEQIU_UID = "4933608730"

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

def check_weibo():
    s = requests.Session()
    s.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
            "AppleWebKit/605.1.15 Version/16.6 Mobile/15E148 "
            "Safari/604.1"
        )
    })

    s.post(
        "https://visitor.passport.weibo.cn/visitor/genvisitor2",
        data={"cb": "visitor_gray_callback", "tid": "", "from": "weibo"},
        headers={
            "Referer": "https://visitor.passport.weibo.cn/visitor/visitor"
        },
        timeout=20
    )

    r = s.get(
        "https://m.weibo.cn/api/container/getIndex",
        params={
            "type": "uid",
            "value": WEIBO_UID,
            "containerid": "107603" + WEIBO_UID
        },
        headers={
            "Referer": "https://m.weibo.cn/",
            "X-Requested-With": "XMLHttpRequest"
        },
        timeout=20
    )
    data = r.json()

    if data.get("ok") != 1:
        raise Exception("微博接口未开放或需要登录")

    posts = [
        card["mblog"]
        for card in data.get("data", {}).get("cards", [])
        if card.get("mblog")
    ]
    name = posts[0].get("user", {}).get("screen_name", WEIBO_UID) if posts else WEIBO_UID
    return f"微博：读取成功，账号 {name}，读取到 {len(posts)} 条动态"

def check_xueqiu():
    s = requests.Session()
    s.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        ),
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
    data = r.json()

    posts = data.get("statuses", [])
    if not isinstance(posts, list):
        raise Exception("雪球返回的数据格式异常")

    if not posts:
        raise Exception("雪球没有返回动态，可能需要登录 Cookie")

    name = posts[0].get("user", {}).get("screen_name", XUEQIU_UID)
    return f"雪球：读取成功，账号 {name}，读取到 {len(posts)} 条动态"

def main():
    results = []

    for func in (check_weibo, check_xueqiu):
        try:
            results.append("✅ " + func())
        except Exception as e:
            results.append("⚠️ " + func.__name__ + "：" + str(e))

    message = "监控数据源测试结果：\n\n" + "\n".join(results)

    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": message},
        timeout=20
    ).raise_for_status()

    print(message)

if __name__ == "__main__":
    main()
