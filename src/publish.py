"""Instagram Graph API でリールを投稿する。動画は公開URL(raw.githubusercontent.com)から取得させる。"""
import os, sys, time, json
import requests

def wait_public(url, size, timeout=180):
    end = time.time() + timeout
    while time.time() < end:
        try:
            r = requests.head(url, timeout=15, allow_redirects=True)
            if r.status_code == 200 and int(r.headers.get("content-length", -1)) == size:
                return
        except requests.RequestException:
            pass
        time.sleep(8)
    raise RuntimeError(f"動画の公開URLが確認できません: {url}")

def post_reel(video_url, caption, dry_run=False):
    ver = os.environ.get("GRAPH_VERSION", "v25.0")
    host = os.environ.get("IG_GRAPH_HOST", "https://graph.facebook.com")
    uid = os.environ.get("IG_USER_ID"); tok = os.environ.get("IG_ACCESS_TOKEN")
    payload = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
    if dry_run:
        print("[dry-run] 投稿内容:", json.dumps(payload, ensure_ascii=False, indent=1)); return None
    if not uid or not tok:
        raise RuntimeError("IG_USER_ID / IG_ACCESS_TOKEN が設定されていません")
    r = requests.post(f"{host}/{ver}/{uid}/media", data={**payload, "access_token": tok}, timeout=60)
    if r.status_code >= 400: raise RuntimeError(f"コンテナ作成に失敗: {r.status_code} {r.text}")
    cid = r.json()["id"]
    for _ in range(60):                       # 最大 約10分
        s = requests.get(f"{host}/{ver}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30).json()
        code = s.get("status_code")
        if code == "FINISHED": break
        if code in ("ERROR", "EXPIRED"): raise RuntimeError(f"動画の処理に失敗: {s}")
        time.sleep(10)
    else:
        raise RuntimeError("動画の処理がタイムアウトしました")
    r = requests.post(f"{host}/{ver}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60)
    if r.status_code >= 400: raise RuntimeError(f"公開に失敗: {r.status_code} {r.text}")
    return r.json().get("id")
