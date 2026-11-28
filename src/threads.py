"""Threads API でテキスト投稿(リンク付き)。コンテナ作成 → 公開の2段階。"""
import os, time
import requests


def _clean(msg, tok):
    return str(msg).replace(tok, "***") if tok else str(msg)


def post_text(text, link=None, dry_run=False):
    host = os.environ.get("THREADS_GRAPH_HOST", "https://graph.threads.net"); ver = os.environ.get("THREADS_VERSION", "v1.0")
    uid = os.environ.get("THREADS_USER_ID"); tok = os.environ.get("THREADS_ACCESS_TOKEN")
    data = {"media_type": "TEXT", "text": text}
    if link: data["link_attachment"] = link
    if dry_run:
        print("[dry-run] Threads に投稿する内容:\n" + text + (f"\n(link_attachment: {link})" if link else "")); return None
    if not uid or not tok:
        raise RuntimeError("THREADS_USER_ID / THREADS_ACCESS_TOKEN が設定されていません")
    r = requests.post(f"{host}/{ver}/{uid}/threads", data={**data, "access_token": tok}, timeout=60)
    if r.status_code >= 400: raise RuntimeError(_clean(f"コンテナ作成に失敗: {r.status_code} {r.text}", tok))
    cid = r.json()["id"]; time.sleep(5)
    r = requests.post(f"{host}/{ver}/{uid}/threads_publish", data={"creation_id": cid, "access_token": tok}, timeout=60)
    if r.status_code >= 400: raise RuntimeError(_clean(f"公開に失敗: {r.status_code} {r.text}", tok))
    return r.json().get("id")
