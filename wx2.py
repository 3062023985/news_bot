import os, re, json, requests, time, pathlib
import config
APPID =config.APPID
APPSECRET = config.APPSECRET

HTML_PATH =config.PATH_F+ "2025-09-03_2051_email_report2.html"   # 本地 HTML 文件
COVER_IMG = config.PATH_F+"WechatIMG107.jpg"     # 64KB 内 JPG 作为封面(thumb)
TITLE = "今日简报"
DIGEST = "昨日新闻"
AUTHOR = "你的名称"
def upload_thumb(token, filepath):
    # 临时素材：type=thumb（必须 JPG 且 ≤64KB）
    with open(filepath, "rb") as f:
        r = requests.post(
            "https://api.weixin.qq.com/cgi-bin/media/upload",
            params={"access_token": token, "type": "thumb"},
            files={"media": ("cover.jpg", f, "image/jpeg")},
            timeout=30
        ).json()
    media_id = r.get("media_id") or r.get("thumb_media_id")  # ← 关键：兼容返回字段
    if not media_id:
        raise RuntimeError(f"upload temp thumb failed: {r}")
    return media_id



def get_token():
    r = requests.get("https://api.weixin.qq.com/cgi-bin/token",
                     params={"grant_type":"client_credential","appid":APPID,"secret":APPSECRET}, timeout=10).json()
    if "access_token" not in r:
        raise RuntimeError(f"get_token failed: {r}")
    return r["access_token"]

def uploadimg_get_url(token, filepath):
    with open(filepath, "rb") as f:
        r = requests.post(f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={token}",
                          files={"media": f}, timeout=30).json()
    if "url" not in r:
        raise RuntimeError(f"uploadimg failed: {r}")
    return r["url"]

IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)

def html_to_wechat_content(token, html_path):
    """读取本地 HTML，上传本地图片到微信CDN并替换 src；去掉 script/link 等不被支持的标签。"""
    html = pathlib.Path(html_path).read_text(encoding="utf-8")

    # 去除 <script> 与 <link>
    html = re.sub(r"<script[\s\S]*?</script>", "", html, flags=re.I)
    html = re.sub(r"<link[^>]*>", "", html, flags=re.I)

    # 处理图片：本地路径 -> uploadimg 返回的微信CDN
    def _replace_img(match):
        src = match.group(1).strip()
        if src.startswith("http"):  # 已是网络图，直接保留
            return match.group(0)
        # 解析为与 HTML 同目录的本地文件
        img_path = pathlib.Path(html_path).parent.joinpath(src).resolve()
        if not img_path.exists():
            return match.group(0)  # 找不到就跳过
        url = uploadimg_get_url(token, str(img_path))
        return match.group(0).replace(src, url)

    html = IMG_RE.sub(_replace_img, html)
    return html

def create_mpnews(token, title, author, digest, content_html, cover_media_id, content_source_url=None):
    url = f"https://api.weixin.qq.com/cgi-bin/media/uploadnews?access_token={token}"
    article = {
        "title": title,
        "author": author,
        "digest": digest,
        "content": content_html,
        "thumb_media_id": cover_media_id,
        "show_cover_pic": 1
    }
    if content_source_url:
        article["content_source_url"] = content_source_url  # 可选：阅读原文跳转你自己的页面
    r = requests.post(url, data=json.dumps({"articles":[article]}, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type":"application/json"}, timeout=30).json()
    if "media_id" not in r:
        raise RuntimeError(f"uploadnews failed: {r}")
    return r["media_id"]

def preview_to_openid(token, mpnews_media_id, openid):
    """给自己预览一条图文（不占群发次数，适合测试号联调）"""
    url = f"https://api.weixin.qq.com/cgi-bin/message/mass/preview?access_token={token}"
    payload = {"touser": openid, "mpnews": {"media_id": mpnews_media_id}, "msgtype": "mpnews"}
    r = requests.post(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type":"application/json"}, timeout=15).json()
    if r.get("errcode") != 0:
        raise RuntimeError(f"preview failed: {r}")
    return r

def get_my_openid(token):
    # 确保你已关注并最近与测试号互动；否则列表可能为空
    r = requests.get("https://api.weixin.qq.com/cgi-bin/user/get",
                     params={"access_token": token}, timeout=10).json()
    return ((r.get("data") or {}).get("openid") or [None])[0]
def get_all_followers(token):
    """分页拉取所有 openid"""
    openids, next_openid = [], ""
    while True:
        r = requests.get(
            "https://api.weixin.qq.com/cgi-bin/user/get",
            params={"access_token": token, "next_openid": next_openid},
            timeout=10
        ).json()
        batch = ((r.get("data") or {}).get("openid")) or []
        openids.extend(batch)
        next_openid = r.get("next_openid") or ""
        if not batch or not next_openid:
            break
    return openids

def preview_to_many(token, mpnews_media_id, openids, sleep_sec=0.2, limit=None):
    ok = fail = 0
    for idx, oid in enumerate(openids, 1):
        if limit and idx > limit:
            break
        try:
            r = preview_to_openid(token, mpnews_media_id, oid)
            ok += 1
        except Exception as e:
            # 如果是 45009（当天配额用尽），直接停止，避免无意义重试
            msg = str(e)
            print(f"[预览失败] {oid}: {msg}")
            if "45009" in msg:
                print("检测到 45009：预览接口当天配额已用尽，停止本次多人预览。")
                break
            fail += 1
        time.sleep(sleep_sec)
    print(f"完成：成功 {ok} 人，失败 {fail} 人（本次尝试 {ok+fail} 人）")

def mass_send_mpnews_all(token, mpnews_media_id, ignore_reprint=0, clientmsgid=None):
    """群发图文给全部粉丝（订阅号每天1次）"""
    url = f"https://api.weixin.qq.com/cgi-bin/message/mass/sendall?access_token={token}"
    payload = {
        "filter": {"is_to_all": True},
        "mpnews": {"media_id": mpnews_media_id},
        "msgtype": "mpnews",
        "send_ignore_reprint": ignore_reprint
    }
    if clientmsgid:
        payload["clientmsgid"] = clientmsgid  # 去重用
    r = requests.post(url, json=payload, timeout=15).json()
    if r.get("errcode") != 0:
        raise RuntimeError(f"mass send failed: {r}")
    return r["msg_id"]



def wx_main(HTML_PATH = config.PATH_F+"2025-09-04_0019_email_report2.html" ):
    APPID = config.APPID
    APPSECRET = config.APPSECRET


    COVER_IMG =config.PATH_F+"WechatIMG107.jpg"  # 64KB 内 JPG 作为封面(thumb)
    TITLE = "今日简报"
    DIGEST = "今日新闻"
    AUTHOR = "新闻机器人"
    token = get_token()
    openid = get_my_openid(token)

    if not openid:
        raise SystemExit("没有粉丝：先用手机关注测试号，并给它发一句话，再运行。")
    cover_id = upload_thumb(token, COVER_IMG)
    print("thumb media_id:", cover_id)  # 打印一下确认拿到的是 thumb 的 id
    content = html_to_wechat_content(token, HTML_PATH)
    media_id = create_mpnews(token, TITLE, AUTHOR, DIGEST, content, cover_id)
    print("mpnews media_id:", media_id)
    openids = get_all_followers(token)
    print("all followers:", openids)
    if not openids:
        raise SystemExit("没有粉丝；先让同事们关注并随便发一句话给测试号。")
    preview_to_many(token, media_id, openids,limit=4)
    print('公众号推荐完成')
def group_main(HTML_PATH = config.PATH_F+"2025-09-04_0019_email_report2.html" ):
    APPID = config.APPID
    APPSECRET = config.APPSECRET


    COVER_IMG =config.PATH_F+"WechatIMG107.jpg"  # 64KB 内 JPG 作为封面(thumb)
    TITLE = "今日简报"
    DIGEST = "今日新闻"
    AUTHOR = "新闻机器人"
    token = get_token()
    openid = get_my_openid(token)
    if not openid:
        raise SystemExit("没有粉丝：先用手机关注测试号，并给它发一句话，再运行。")
    cover_id = upload_thumb(token, COVER_IMG)
    print("thumb media_id:", cover_id)  # 打印一下确认拿到的是 thumb 的 id
    content = html_to_wechat_content(token, HTML_PATH)
    media_id = create_mpnews(token, TITLE, AUTHOR, DIGEST, content, cover_id)
    print("mpnews media_id:", media_id)
    msg_id = mass_send_mpnews_all(token, media_id, clientmsgid=f"daily_{time.strftime('%Y%m%d')}")
    print("群发已提交，msg_id:", msg_id)


if __name__ == "__main__":
    wx_main()

    '''token = get_token()
    openid = get_my_openid(token)
    HTML_PATH = config.PATH_F + "2025-09-03_2350_email_report2.html"
    if not openid:
        raise SystemExit("没有粉丝：先用手机关注测试号，并给它发一句话，再运行。")
    cover_id = upload_thumb(token, COVER_IMG)
    print("thumb media_id:", cover_id)  # 打印一下确认拿到的是 thumb 的 id
    content = html_to_wechat_content(token, HTML_PATH)
    media_id = create_mpnews(token, TITLE, AUTHOR, DIGEST, content, cover_id)
    print("mpnews media_id:", media_id)
    openids = get_all_followers(token)
    if not openids:
        raise SystemExit("没有粉丝；先让同事们关注并随便发一句话给测试号。")
    preview_to_many(token, media_id, openids)'''





