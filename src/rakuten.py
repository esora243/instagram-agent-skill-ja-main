"""楽天市場 商品検索API(openapi.rakuten.co.jp)。applicationId と accessKey の両方が必須。"""
import os, time
import requests

DEFAULT_ENDPOINT = "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20260701"


def _first_image(x):
    imgs = x.get("mediumImageUrls") or []
    if imgs:
        i = imgs[0]
        return i.get("imageUrl") if isinstance(i, dict) else i
    return None


def normalize(raw):
    """formatVersion 1(Item でくるむ)と 2(平らな形)の両方を受け付ける。"""
    x = raw.get("Item", raw)
    return {"code": x.get("itemCode"), "name": x.get("itemName", ""), "price": int(x.get("itemPrice") or 0),
            "url": x.get("affiliateUrl") or "", "plain_url": x.get("itemUrl") or "", "shop": x.get("shopName", ""),
            "rating": float(x.get("reviewAverage") or 0), "reviews": int(x.get("reviewCount") or 0),
            "image": _first_image(x)}


def search(keyword, cfg, hits=30):
    app = os.environ.get("RAKUTEN_APP_ID"); key = os.environ.get("RAKUTEN_ACCESS_KEY"); aff = os.environ.get("RAKUTEN_AFFILIATE_ID")
    if not app or not key or not aff:
        raise RuntimeError("RAKUTEN_APP_ID / RAKUTEN_ACCESS_KEY / RAKUTEN_AFFILIATE_ID が設定されていません")
    params = {"applicationId": app, "affiliateId": aff, "keyword": keyword, "hits": hits, "format": "json",
              "formatVersion": 2, "sort": "-reviewCount", "availability": 1}
    headers = {"accessKey": key, "Referer": cfg.get("referer", "https://github.com/")}   # キーはURLに残さずヘッダーで送る
    r = requests.get(cfg.get("rakuten_endpoint", DEFAULT_ENDPOINT), params=params, headers=headers, timeout=30)
    time.sleep(1.5)                                   # 連続アクセスを避ける(1.5秒以上が推奨)
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"楽天APIの応答を読めません(HTTP {r.status_code})")
    if r.status_code >= 400 or "error" in data:
        raise RuntimeError(f"楽天APIのエラー: HTTP {r.status_code} {data.get('error')} {data.get('error_description','')}")
    return [normalize(i) for i in data.get("Items", [])]
