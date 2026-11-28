"""使い方:
  python -m src.run build              台本生成 → 動画作成(out/ に出力、videos/ に保存、history 更新)
  python -m src.run publish [--dry-run] out/ の動画をInstagramに投稿
  python -m src.run sample [hq]        API なしで tests/ のサンプル台本から動画を作る(動作確認)
"""
import json, os, shutil, subprocess, sys, datetime as dt
import yaml
from . import engine, tts, generate, publish

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
def load_cfg():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f: return yaml.safe_load(f)
def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d")

def make_video(script, cfg, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    wav = os.path.join(out_dir, "voice.wav"); silent = os.path.join(out_dir, "silent.mp4"); final = os.path.join(out_dir, "video.mp4")
    v = cfg.get("voice", {})
    timeline, total = tts.build(script["scenes"], wav, v.get("speed", 1.12), v.get("half_tone", 0.0))
    engine.render(timeline, total, cfg["handle"], silent)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-t", f"{total:.2f}", final], check=True)
    return final, total

def cmd_build(script_path=None):
    cfg = load_cfg(); hp = os.path.join(ROOT, "data", "history.json")
    history = json.load(open(hp, encoding="utf-8"))
    if script_path: script = json.load(open(script_path, encoding="utf-8"))
    else: script = generate.make_script(cfg, history)
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
    final, total = make_video(script, cfg, OUT)
    caption = generate.build_caption(cfg, script)
    d = today(); rel = f"videos/{d}.mp4"
    os.makedirs(os.path.join(ROOT, "videos"), exist_ok=True)
    shutil.copy(final, os.path.join(ROOT, rel))
    json.dump(script, open(os.path.join(OUT, "script.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, "caption.txt"), "w", encoding="utf-8").write(caption)
    json.dump({"date": d, "video": rel, "size": os.path.getsize(final), "seconds": round(total, 1)},
              open(os.path.join(OUT, "meta.json"), "w"), indent=1)
    history.append({"date": d, "topic": script["topic"], "title": script["title"]})
    json.dump(history, open(hp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"build ok: {rel} ({total:.0f}秒) / テーマ: {script['topic']}")

def cmd_publish(dry=False):
    meta = json.load(open(os.path.join(OUT, "meta.json")))
    caption = open(os.path.join(OUT, "caption.txt"), encoding="utf-8").read()
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO"); branch = os.environ.get("VIDEO_BRANCH", "main")
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/{meta['video']}"
    if not dry: publish.wait_public(url, meta["size"])
    mid = publish.post_reel(url, caption, dry_run=dry)
    print("publish ok:", mid)

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == "build": cmd_build(a[1] if len(a) > 1 else None)
    elif a[0] == "publish": cmd_publish("--dry-run" in a)
    elif a[0] == "sample":
        cfg = load_cfg(); name = "sample_script_hq.json" if a[1:2] == ["hq"] else "sample_script.json"
        s = json.load(open(os.path.join(ROOT, "tests", name), encoding="utf-8"))
        errs = generate.validate(s, cfg["target_seconds"]); print("validate:", errs or "OK")
        final, total = make_video(s, cfg, os.path.join(ROOT, "out_sample")); print("sample ok:", final, round(total, 1))
    else: print(__doc__)
