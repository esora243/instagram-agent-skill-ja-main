"""使い方:
  python -m src.affiliate prepare [--fixture ファイル]   商品を選んで投稿文を作る(out_aff/post.json)。--fixture は楽天APIの代わりに保存済みの応答を使う
  python -m src.affiliate publish [--dry-run]            post.json を Threads に投稿し、履歴に記録する
"""
import datetime as dt, json, os, re, sys
import yaml
from . import rakuten, threads

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out_aff"); HIST = os.path.join(ROOT, "data", "affiliate_history.json")
MAX_LEN = 450

def load_cfg():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f: return yaml.safe_load(f)
def today(): return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()

def load_hist():
    return json.load(open(HIST, encoding="utf-8")) if os.path.exists(HIST) else []

def pick(items, cfg, hist, now=None):
    now = now or today(); a = cfg["affiliate"]; recent = set()
    for h in hist:
        try: age = (now - dt.date.fromisoformat(h["date"])).days
        except Exception: continue
        if age < a.get("cooldown_days", 90): recent.add(h.get("code"))
    ok = []
    for it in items:
        if not it["url"] or not it["code"] or it["code"] in recent: continue
        if it["reviews"] < a["min_reviews"] or it["rating"] < a["min_rating"]: continue
        if not (a["price_min"] <= it["price"] <= a["price_max"]): continue
        if any(w in it["name"] for w in a["exclude_words"]): continue
        ok.append(it)
    ok.sort(key=lambda i: (i["reviews"], i["rating"]), reverse=True)
    return ok[0] if ok else None

def check_text(text, cfg):
    """投稿文の機械チェック。問題があれば理由のリストを返す。"""
    a = cfg["affiliate"]; errs = []
    if "【PR】" not in text: errs.append("【PR】の表示がありません")
    if "広告" not in text: errs.append("広告である旨の記載がありません")
    for w in a["banned_phrases"]:
        if w in text: errs.append(f"使えない表現: {w}")
    if len(text) > MAX_LEN: errs.append(f"長すぎます({len(text)}字)")
    return errs

def short_name(name, n=48):
    name = re.sub(r"[【\[].{0,20}?[】\]]", "", name).strip(); name = re.sub(r"\s+", " ", name)
    return name if len(name) <= n else name[:n - 1] + "…"

def compose(item, intro, cfg):
    a = cfg["affiliate"]
    lines = ["【PR】楽天市場で見つけた商品", ""]
    if intro: lines += [intro.strip(), ""]
    lines += [short_name(item["name"]), f"価格: {item['price']:,}円(執筆時点・価格は変動します)"]
    if item["reviews"]: lines.append(f"レビュー: {item['rating']:.1f}({item['reviews']:,}件)")
    lines += [item["url"], a.get("disclosure", "※アフィリエイト広告を含みます")]
    return "\n".join(lines)

INTRO_SYSTEM = """あなたは医学生向けの情報アカウントの中の人です。渡された商品情報「だけ」を根拠に、紹介の一言を書きます。
- 60〜110字、口語、絵文字なし、1〜2文。
- 渡された情報にない事実(性能・使い心地・受賞・効果)を書かない。
- 効能・効果・治療・予防・改善を連想させる表現、最上級(最安・No.1・日本一)、断定や保証(必ず・絶対)を使わない。
- 医学生・医療系の学習や実習で使う場面を、控えめに想像させる程度にとどめる。
出力は、紹介文の本文のみ。"""

def make_intro(item, cfg, llm=None):
    if not cfg["affiliate"].get("use_llm", True): return ""
    if llm is None:
        from .generate import call_llm as llm
    info = json.dumps({"商品名": short_name(item["name"], 80), "価格": item["price"], "ショップ": item["shop"],
                       "レビュー平均": item["rating"], "レビュー件数": item["reviews"]}, ensure_ascii=False)
    last = []
    for _ in range(3):
        txt = llm(INTRO_SYSTEM + ("\n前回の問題: " + " / ".join(last) if last else ""), info, 300).strip()
        txt = txt.strip("「」\"' \n")
        probe = "【PR】広告 " + txt
        last = [e for e in check_text(probe, cfg) if "使えない表現" in e]
        if not last and 20 <= len(txt) <= 140: return txt
    return ""        # 通らなければ、紹介文なしの定型文にする

def prepare(fixture=None, llm=None):
    cfg = load_cfg(); a = cfg["affiliate"]; os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "post.json")
    if not a.get("enabled", True):
        json.dump({"skip": True, "reason": "disabled"}, open(out, "w")); print("affiliate: 無効です"); return
    hist = load_hist(); kws = a["keywords"]; start = len(hist) % len(kws); item = None
    for k in range(len(kws)):                                    # 見つからなければ次のキーワードへ
        kw = kws[(start + k) % len(kws)]
        if fixture: items = [rakuten.normalize(x) for x in json.load(open(fixture, encoding="utf-8")).get("Items", [])]
        else: items = rakuten.search(kw, a)
        item = pick(items, cfg=cfg, hist=hist) if items else None
        if item: break
        if fixture: break
    if not item:
        json.dump({"skip": True, "reason": "条件を満たす商品がありません"}, open(out, "w"), ensure_ascii=False)
        print("affiliate: 条件を満たす商品が見つかりませんでした(今日は投稿しません)"); return
    text = compose(item, make_intro(item, cfg, llm), cfg)
    errs = check_text(text, cfg)
    if errs:                                                     # 機械チェックに通らなければ投稿しない
        json.dump({"skip": True, "reason": "; ".join(errs)}, open(out, "w"), ensure_ascii=False)
        print("affiliate: 投稿文のチェックに失敗:", errs); return
    json.dump({"skip": False, "text": text, "link": item["url"], "item": item, "keyword": kw if not fixture else "fixture"},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("affiliate: 投稿文を作成しました\n---\n" + text)

def publish(dry=False):
    p = json.load(open(os.path.join(OUT, "post.json"), encoding="utf-8"))
    if p.get("skip"): print("skip:", p.get("reason")); return
    pid = threads.post_text(p["text"], p["link"], dry_run=dry)
    if not dry:
        h = load_hist(); h.append({"date": today().isoformat(), "code": p["item"]["code"], "name": p["item"]["name"], "threads_id": pid})
        json.dump(h, open(HIST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("publish ok:", pid)

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == "prepare": prepare(a[a.index("--fixture") + 1] if "--fixture" in a else None)
    elif a[0] == "publish": publish("--dry-run" in a)
    else: print(__doc__)
