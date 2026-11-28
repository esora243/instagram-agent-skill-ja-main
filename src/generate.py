"""台本の生成 → 医療編集者による事実確認 → 不合格なら再生成。合格しなければ例外(投稿しない)。"""
import json, os, re

SCENE_SPEC = """シーンの種類と必須フィールド(すべて日本語):
- hook:     {"type":"hook","text":"最初の問いかけ(20字前後・改行可)","sub":"任意の補足","narration":"読み上げ"}
- bignum:   {"type":"bignum","title":"任意","label":"数字の説明","prefix":"約(任意)","number":数値,"unit":"単位","caption":"任意の補足","narration":"..."}
- steps:    {"type":"steps","title":"見出し","items":["手順1(18字以内)","手順2","手順3"],"narration":"..."}   ※items は2〜5個
- compare:  {"type":"compare","title":"見出し","unit":"単位","left":{"label":"","value":数値,"note":"任意"},"right":{"label":"","value":数値,"note":"任意"},"narration":"..."}
- timeline: {"type":"timeline","title":"見出し","start":"0日","end":"120日","total":120,"unit":"日","label":"任意の結び","narration":"..."}
- cta:      {"type":"cta","text":"保存を促す一言","sub":"任意","narration":"..."}
(以下は、体の中の「しくみ」を動く図で見せるシーン。細胞や病原体が実際に動く。可能な限り使うこと)
- engulf:   {"type":"engulf","title":"見出し","actor":"neutrophil|macrophage","target":"bacterium|virus|cancer","count":1〜5,"wound":true|false,"label_before":"① 集まる","label_after":"② 取り込んで分解する","narration":"..."}
- signal:   {"type":"signal","title":"見出し","from":"macrophage|neutrophil|bcell","to":"tcell|bcell","antigen":true|false,"labels":["①近づく","②目印を見せる","③活性化する"],"narration":"..."}
- graph:    {"type":"graph","title":"見出し","x_label":"時間","y_label":"抗体の量","curves":[{"label":"1回目","t0":0.1,"w":0.2,"peak":0.36},{"label":"2回目","t0":0.55,"w":0.08,"peak":0.95}],"markers":[{"x":0.1,"label":"1回目の感染"},{"x":0.55,"label":"2回目の感染"}],"note":"任意","narration":"..."}   ※curves は1〜3本。t0 は立ち上がり位置(0〜1)、w は頂点までの幅、peak は高さ(0〜1)
- multiply: {"type":"multiply","title":"見出し","kind":"cancer|bacterium|cell","start":1,"doublings":3〜7,"label":"細胞の数","caption":"任意の一言","narration":"..."}
※ 動く図のシーン(engulf/signal/graph/multiply)は、題材が細胞・免疫・感染・がんなどの場合は 2 つ以上使う。ほかの題材(臓器・栄養・生理)は数字・手順・比較・タイムラインで構成してよい。
※ narration は 1 シーン 1〜3 文。画面の文字は説明の繰り返しにせず、短く。"""

SYSTEM_GEN = f"""あなたは、医学生・一般向けの医療雑学ショート動画(縦型・30〜60秒)の台本作家です。
出力は JSON のみ(前後の説明やコードフェンスは不要)。

【守ること】
- 医学的に確立した事実だけを書く。俗説・都市伝説・出典が曖昧な数字は使わない。数値は「約」を付け、幅のあるものは断定しない。
- 診断・治療・服薬・健康法の指示はしない。不安をあおらない。
- 1本1テーマ。冒頭は問いかけ(hook)、最後は保存を促す cta。シーンは 5〜8 個。
- narration は話し言葉で、1シーン1〜2文(合計 35〜60 秒程度)。難読語はひらがな混じりでもよい。
- 画面の文字は短く。1行は全角18字程度まで。

{SCENE_SPEC}

JSON 全体の形:
{{"topic":"テーマ名","title":"動画のタイトル","caption":"投稿文(2〜3文)","hashtags":["#...","#..."],
 "scenes":[...],
 "claims":[{{"claim":"動画で述べる事実を1文で","basis":"その根拠(教科書・ガイドライン等の一般的な知見)"}}]}}
claims には、動画内の事実の主張をすべて列挙すること。"""

SYSTEM_CHECK = """あなたは医学教育に携わる厳格な編集者です。渡された動画台本の事実関係を検証します。
出力は JSON のみ: {"verdict":"pass"|"fail","issues":[{"claim":"","problem":"","severity":"high"|"low"}]}
- 事実として誤り、または一般に確立していない・出典が曖昧・断定しすぎな記述は severity "high"。
- 表現の好みや軽微な簡略化は "low"。
- severity "high" が1つでもあれば verdict は "fail"。
- 診断・治療・服薬の指示や、不安をあおる表現があれば "high"。"""


def call_llm(system, user, max_tokens=4000):
    import anthropic
    client = anthropic.Anthropic()
    model = os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-5-5"
    r = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                               messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


def parse_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("JSON が見つかりません")
    return json.loads(text[i:j + 1])


NEED = {"hook": ["text"], "bignum": ["label", "number"], "steps": ["title", "items"],
        "compare": ["title", "left", "right"], "timeline": ["title"], "cta": ["text"],
        "engulf": ["title", "actor", "target"], "signal": ["title", "from", "to"],
        "graph": ["title", "curves"], "multiply": ["title", "kind"]}
KINDS = {"engulf": {"actor": {"neutrophil", "macrophage"}, "target": {"bacterium", "virus", "cancer"}},
         "signal": {"from": {"macrophage", "neutrophil", "bcell"}, "to": {"tcell", "bcell"}},
         "multiply": {"kind": {"cancer", "bacterium", "cell"}}}

def validate(s, target, speed=1.12):
    errs = []
    sc = s.get("scenes") or []
    if not (4 <= len(sc) <= 9): errs.append("シーン数は4〜9個")
    if sc and sc[0].get("type") != "hook": errs.append("最初は hook")
    if sc and sc[-1].get("type") != "cta": errs.append("最後は cta")
    chars = 0
    for i, x in enumerate(sc):
        t = x.get("type")
        if t not in NEED: errs.append(f"{i}: 未知の type {t}"); continue
        for k in NEED[t]:
            if k not in x: errs.append(f"{i}({t}): {k} がありません")
        if not str(x.get("narration", "")).strip(): errs.append(f"{i}: narration が空")
        chars += len(str(x.get("narration", "")))
        if t == "steps" and not (2 <= len(x.get("items", [])) <= 5): errs.append(f"{i}: items は2〜5個")
        for fld, allowed in KINDS.get(t, {}).items():
            if x.get(fld) not in allowed: errs.append(f"{i}({t}): {fld} は {sorted(allowed)} のいずれか")
        if t == "graph":
            cv = x.get("curves") or []
            if not (1 <= len(cv) <= 3) or not all(isinstance(c.get("peak"), (int, float)) and isinstance(c.get("t0"), (int, float)) for c in cv):
                errs.append(f"{i}: curves は1〜3本で、t0 と peak は数値")
        if t == "bignum" and not isinstance(x.get("number"), (int, float)): errs.append(f"{i}: number は数値")
        if t == "compare":
            for side in ("left", "right"):
                if not isinstance(x.get(side, {}).get("value"), (int, float)): errs.append(f"{i}: {side}.value は数値")
    for k in ("topic", "title", "caption", "claims"):
        if not s.get(k): errs.append(f"{k} がありません")
    # 読み上げは速度1.0で1秒あたり約 5.8 文字として概算
    est = chars / (5.8 * speed)
    if sc and not (target[0] - 10 <= est <= target[1] + 10): errs.append(f"ナレーションの長さが目安外(約{est:.0f}秒)")
    return errs


def make_script(cfg, history, llm=call_llm):
    cats = cfg["categories"]; cat = cats[len(history) % len(cats)]
    past = "、".join(h.get("topic", "") for h in history[-60:]) or "(まだありません)"
    base = f"今日のカテゴリ: {cat}\n過去に扱ったテーマ(重複禁止): {past}\n新しいテーマを1つ選び、台本を作ってください。"
    feedback = ""; last_issues = None
    for attempt in range(1, cfg.get("max_attempts", 3) + 1):
        raw = llm(SYSTEM_GEN, base + feedback)
        try:
            s = parse_json(raw)
        except Exception as e:
            feedback = f"\n\n前回は JSON として読めませんでした({e})。JSON のみで出力してください。"; continue
        errs = validate(s, cfg.get("target_seconds", [35, 65]), cfg.get("voice", {}).get("speed", 1.12))
        if errs:
            feedback = "\n\n前回の台本は次の点を直してください:\n- " + "\n- ".join(errs); last_issues = errs; continue
        chk = parse_json(llm(SYSTEM_CHECK, json.dumps(s, ensure_ascii=False, indent=1)))
        high = [i for i in chk.get("issues", []) if i.get("severity") == "high"]
        if chk.get("verdict") == "pass" and not high:
            s["_review"] = {"attempt": attempt, "issues": chk.get("issues", [])}
            s["_category"] = cat
            return s
        last_issues = high or chk.get("issues")
        feedback = "\n\n事実確認で次の指摘がありました。該当部分を削る・正確にする・別の題材にするなどして直してください:\n" + \
                   json.dumps(last_issues, ensure_ascii=False)
    raise RuntimeError(f"{cfg.get('max_attempts',3)}回試しても事実確認を通過しませんでした。今日は投稿しません。\n最後の指摘: {last_issues}")


def build_caption(cfg, s):
    tags = list(dict.fromkeys(cfg.get("base_hashtags", []) + [t if t.startswith("#") else "#" + t for t in s.get("hashtags", [])]))[:8]
    return f"{s['caption'].strip()}\n{cfg.get('disclaimer','')}\n{' '.join(tags)}".strip()
