# reel-factory — 医療雑学リールを毎日自動で作って投稿する

毎日 09:00(JST)に GitHub Actions が動き、次の順で処理します。

1. **台本の生成**(Claude API)― 未使用のテーマを1つ選び、構造化した台本(JSON)を作る
2. **事実確認**(別プロンプトの「厳格な編集者」)― 誤り・断定しすぎがあれば再生成。3回で通らなければ **今日は投稿しない**(Issue が立つ)
3. **動画の作成** ― アニメーション + 男性の落ち着いた読み上げ + 字幕 + 控えめなBGM・効果音(縦型 1080×1920、約40〜65秒)
4. **投稿** ― Instagram Graph API でリール投稿(既定は **承認してから投稿**)

動画は `videos/日付.mp4` に保存され、その公開URL(raw.githubusercontent.com)を Instagram に渡します。
**そのため、リポジトリは Public にしてください。(既存のスキルのリポジトリに重ねて置く場合は、この説明書は REEL_FACTORY.md という名前です)**

## セットアップ(初回のみ)

### 1. リポジトリ
- GitHub で新しい **Public** リポジトリを作り、このフォルダの中身をすべて push する。
- Settings → Actions → General → **Workflow permissions** を「Read and write permissions」にする。

### 2. Secrets / Variables(Settings → Secrets and variables → Actions)
| 種類 | 名前 | 内容 |
|---|---|---|
| Secret | `ANTHROPIC_API_KEY` | Anthropic API のキー |
| Secret | `IG_USER_ID` | Instagram ビジネスアカウントの ID |
| Secret | `IG_ACCESS_TOKEN` | 投稿権限(`instagram_content_publish` など)を持つ、有効期限の長いトークン |
| Variable | `AUTO_PUBLISH` | **最初は作らない**(承認制になる)。完全自動にするときだけ `true` |
| Variable | `ANTHROPIC_MODEL` | 任意。台本生成に使うモデル名を変えたいとき |

> Instagram 側の準備(プロアカウント化、Facebook ページとの連携、Meta for Developers でのアプリ作成、
> トークン取得)は Meta の仕様変更が多いので、最新の公式ドキュメント
> 「Instagram Platform / Content Publishing」を確認してください。
> 既定の接続先は `https://graph.facebook.com`、API バージョンは `v25.0` です(公式ドキュメントの現行例に合わせています)
> (環境変数 `IG_GRAPH_HOST` / `GRAPH_VERSION` で変更できます)。

### 3. Environments(Settings → Environments)
- `approval` を作り、**Required reviewers に自分を追加**する(投稿前の承認ゲート)。
- `auto-publish` を作る(保護ルールなし。完全自動にするときに使われる)。

### 4. 動作確認(この順で)
1. Actions → **daily-reel** → *Run workflow* → `dry_run = true`
   → 台本・動画だけ作って止まる。`out/` の成果物(Artifact)で動画と `script.json`(根拠つき)を確認。
2. もう一度 *Run workflow* → `dry_run = false`
   → 承認待ちで止まる。内容を確認して **Approve** すると投稿される。
3. 数日運用して問題なければ、必要なら Variable `AUTO_PUBLISH=true` で完全自動にする。

## 毎日の流れ
- 既定(承認制): 09:00 に動画ができる → 通知が来る → 確認して Approve → 投稿
- `AUTO_PUBLISH=true`: 承認なしでそのまま投稿
- 失敗・事実確認の不合格: **投稿せず**、リポジトリに Issue が自動で立つ

## 動画の中身(シーンの部品)
台本(JSON)は、次のシーンの組み合わせです。AI が題材に合わせて選びます。

| 種類 | 見せるもの |
|---|---|
| hook / cta | 問いかけ / 保存を促す締め |
| bignum / steps / compare / timeline | 大きな数字 / 手順 / 比較 / 時間の流れ |
| **engulf** | 白血球(好中球・マクロファージ)が、細菌・ウイルス・がん細胞を取り込んで分解する |
| **signal** | 細胞が目印を見せて、T細胞などに信号を伝え、活性化する |
| **graph** | 抗体の量などの曲線(1〜3本)と、時点のしるし |
| **multiply** | 細胞・細菌が倍々に増える(個数のカウンター付き) |

全シーンに、文ごとの字幕、BGM、効果音、ゆっくりしたカメラの動きが付きます。
新しい部品を足すときは `src/engine.py` に描画関数を追加し、`SCENES` に登録、
`src/generate.py` の `SCENE_SPEC` / `NEED` / `KINDS` に仕様を書き足してください。

## 設定(config.yaml)
アカウント名、テーマのカテゴリ(毎日ローテーション)、長さの目安、ハッシュタグ、免責文を変えられます。

## ローカルでの確認
```bash
sudo apt-get install -y ffmpeg fonts-noto-cjk cmake
pip install -r requirements.txt
python -m src.run sample          # API なしで tests/sample_script.json から動画を作る
python -m src.run build           # 台本生成から(ANTHROPIC_API_KEY が必要)
python -m src.run publish --dry-run
```

## 注意(必ず読んでください)
- **医療情報の自動公開にはリスクがあります。** 事実確認の工程は入れていますが、AI による確認は完全ではありません。
  最初の数週間は承認制で、`script.json` の `claims`(主張と根拠)を見ながら運用することを強くおすすめします。
- 台本は、用意した部品(上の表)の組み合わせです。免疫・感染・がんのような「細胞が動くしくみ」の題材は、
  動く図で見せられます。一方、臓器・栄養・生理などの題材は、数字・手順・比較・グラフ中心になります。
  1本ずつ演出を手で作り込んだ動画に比べると、表現は定型的で、細かい見せ場の作り込みはできません。
- 台本はAIが毎日書くため、**画面の重なりや見づらさは、実際に作ってみないと分かりません**。
  承認の前に、必ず動画(Artifact の `out/video.mp4`)を再生して確認してください。
- 読み上げは Open JTalk(無料)です。人の声より機械的で、難読語を誤読することがあります。
- Instagram のトークンには有効期限があります。期限切れで投稿に失敗すると Issue が立つので、その場合は更新してください。
- 動画は毎日 約5MB 増えます。ワークフローは直近14本だけ残して古いファイルを削除しますが、Git の履歴には残ります。
- GitHub のスケジュール実行は数分〜数十分遅れることがあります。長期間リポジトリに動きがないと、
  スケジュールが自動で止まることがあるため、止まっていないか時々確認してください。

---

# 楽天アフィリエイト → Threads の自動投稿

毎日 12:00(JST)に `daily-affiliate` が動きます(リールの 09:00 とは別のワークフロー)。

1. 楽天市場 商品検索API で、`config.yaml` のキーワード(医学生向けの書籍・文具など)から商品を探す
2. 条件(レビュー件数・平均、価格帯、除外ワード、90日以内に紹介した商品でないこと)で1つ選ぶ
3. 商品情報**だけ**を根拠に、AI が紹介の一言を書く(効能・最上級・断定の表現は機械チェックで弾く。通らなければ定型文のみ)
4. 【PR】と広告の表示を入れた投稿文を、Threads にリンク付きで投稿する(既定は承認してから投稿)

## 追加で必要なもの

| 種類 | 名前 | 取得先 |
|---|---|---|
| Secret | `RAKUTEN_APP_ID` | 楽天ウェブサービス(webservice.rakuten.co.jp)でアプリを登録。UUID 形式のアプリID |
| Secret | `RAKUTEN_ACCESS_KEY` | 同じアプリの画面に出る accessKey |
| Secret | `RAKUTEN_AFFILIATE_ID` | 楽天アフィリエイト(affiliate.rakuten.co.jp)のアフィリエイトID |
| Secret | `THREADS_USER_ID` | Threads のユーザーID(数字) |
| Secret | `THREADS_ACCESS_TOKEN` | Meta for Developers で Threads API を設定して発行。権限は `threads_basic` と `threads_content_publish` |
| Variable | `AUTO_PUBLISH_AFFILIATE` | 最初は作らない(承認制)。完全自動にするときだけ `true` |

- `config.yaml` の `affiliate.referer` を、自分のリポジトリのURLに直してください(楽天APIが Referer を求めます)。
- Threads の自分のアカウントだけに投稿する間は、アプリの審査なしで使えるとされています(公式ドキュメントの記述。最新を確認してください)。

## 動作確認
```bash
python -m unittest tests.test_affiliate -v     # キーなしで、選別・チェック・API呼び出しの形を確認(11件)
```
その後、Actions → **daily-affiliate** → *Run workflow*(`dry_run=true`)で、本物のキーで投稿文の作成まで試してください。

## 守ること(重要)
- **広告表示**: 投稿文には必ず【PR】と広告の注記を入れます(機械チェックで、無ければ投稿しません)。広告であることを隠す宣伝は規制の対象です。
- **医療・健康の表現**: 効能・効果・予防・治療を連想させる表現は禁止ワードで弾きます。サプリ・医薬品・健康食品などは商品ごと除外します。
  ただし機械チェックは完全ではないので、承認制の間は、投稿文を毎回読んでから承認してください。
- **規約の確認**: 楽天アフィリエイトの規約(SNSでの掲載ルール)と Threads の規約・自動化のルールは、ご自身で確認してください。
  このシステムは、それらへの適合を保証しません。
- **頻度**: 1日1回に絞ってあります。増やすとスパムと判断されるおそれがあります。
- **楽天APIのIP制限**: 楽天側でアクセス元IPを制限する設定にしていると、GitHub Actions(IPが毎回変わる)からは通りません。制限は設けないでください。
- **キーの扱い**: キーは GitHub の Secrets にだけ置き、チャットやコードに貼らないでください。

---

# この環境で確認できた接続情報(秘密ではない値)

| 項目 | 値 | 確認元 |
|---|---|---|
| Instagram アカウント | `happy.medical` | Windsor.ai の接続一覧 |
| Instagram のアカウントID(`IG_USER_ID` に設定する値) | `17841472702135836` | Windsor.ai の接続一覧 |
| Threads | **Windsor.ai では未接続**(アカウントが空) | Windsor.ai の接続一覧 |

- アクセストークンは**ここには書きません**。GitHub の Secrets にだけ登録してください。
- `EAA` で始まるトークンは、Facebook ログイン方式(`graph.facebook.com`)のものです。このシステムの既定の接続先と合っています。
  Threads API(`graph.threads.net`)は、Threads 用に別に発行したトークンを使うため、`EAA` のトークンはそのままでは使えない可能性が高いです
  (未確認)。Threads のトークンは、Meta for Developers の Threads API の設定から別に発行してください。
- トークンの有効期限と権限は、Meta の「アクセストークンデバッガー」(developers.facebook.com/tools/debug/accesstoken)で確認できます。
  投稿に必要な権限(`instagram_content_publish` など)が付いているか、期限が切れていないかを確認してください。
