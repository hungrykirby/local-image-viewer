# CLAUDE.md

このファイルは、このリポジトリのコードを扱うときに Claude Code（claude.ai/code）が従う指針をまとめたものです。

## 概要

LAN 内だけで使う画像ビュアー。`convert.py` が元の画像から軽量版（縮小した WebP）を作り、PC 上の Flask サーバー（`server.py`）が軽量版だけを、iPad・Android・PC のブラウザで開く 1 ページの画面（`index.html`）に配信する。軽量版が無い画像は画面に出ない。Android アプリ「Nightdrop」から送られた画像の受信も行う（`receiver.py`）。ビルド手順・テストスイート・リンターの設定はない。依存ライブラリは Flask、任意で waitress、`convert.py` だけが使う Pillow（`requirements.txt`）。画面の文言・コメント・README は日本語で書く。

## コマンド

主な動作環境は Windows / PowerShell（README のとおり）。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe convert.py  # 軽量版を作る（作った画像だけが画面に出る）
.\.venv\Scripts\python.exe server.py   # http://127.0.0.1:5000/images（0.0.0.0:5000 で待ち受ける）
```

macOS / Linux では `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python convert.py && .venv/bin/python server.py`。`server.py` は waitress を import できればそれを使い、できなければ Flask の開発用サーバーを使う。`python convert.py [フォルダ] [--estimate] [--force] [--rebuild] [--clean] [--workers N]` は軽量版を作る（「アーキテクチャ」を参照）。サーバーの起動中にも実行できる。フォルダを渡すと、変換元のうちその中だけを変換する。`convert.py` は変換を始める前に、軽量版フォルダのドライブの空き容量と、必要な容量の見込みを表示する。見込みは、変換済みの画像が `ESTIMATE_SAMPLE` 枚以上あればその実績の縮小率から、なければその枚数をランダムに選んでメモリ上で変換した縮小率から出す。空き容量が足りない見込みのときは、`--force` が無ければ変換を始めない。`--estimate` は表示だけで終わる。

設定は `server.py` と同じフォルダの `.env` から `config.py` が読み込む（`.env.example` を参照。環境変数で指定した値が優先される）：`VIEWER_UPLOAD_TOKEN`、`VIEWER_LIBRARY_DIR`、`VIEWER_DATA_DIR`、`VIEWER_MAX_UPLOAD_MB`、`VIEWER_HOST`、`VIEWER_PORT`、`VIEWER_SOURCE_DIRS`（変換元のフォルダ。`os.pathsep` 区切りで、Windows は `;`、それ以外は `:`）、`VIEWER_LIGHT_DIR`（軽量版フォルダ。初期値 `<データフォルダ>/light`）、`VIEWER_LIGHT_MAX_PX`（2752。13 インチの iPad Pro の画面の長辺）、`VIEWER_LIGHT_QUALITY`（85）。トークンが未設定の場合、受信 API は 503 を返す。受信フォルダ（`VIEWER_LIBRARY_DIR`。コードでは `LIBRARY_DIR` / "library" と呼ぶ）の初期値はリポジトリの外の `~/Pictures/Nightdrop`。`~` はホームフォルダに展開し、相対パスは `server.py` のあるフォルダを基準に解決する。

その場での動作確認では、`server.py`・`receiver.py`・`config.py`・`light.py`・`convert.py`・`index.html` を一時フォルダにコピーし、`VIEWER_LIBRARY_DIR` を一時的なパスにして（指定しないと本物の `~/Pictures/Nightdrop` に書き込む）、そのフォルダで `convert.py` を実行してから `server.app.test_client()` を使う。サーバーと `convert.py` は自分と同じフォルダに `folders.json` と `data/`（`data/light/` を含む）を書き込むため。`../Nightdrop/tool/flask_integration_test.sh` は、このサーバーの一時的なコピーに対してアプリの結合テストを実行するスクリプトだが、`config.py` と `light.py` をコピーしないため、そのままでは動かない（2026-12-21 時点）。別に起動したサーバーに対しては、`NIGHTDROP_FLASK_URL`・`NIGHTDROP_FLASK_TOKEN`・`NIGHTDROP_FLASK_LIBRARY` を指定して、`../Nightdrop` で `flutter test test/integration` を実行できる。

## アーキテクチャ

- **画像は番号で指定する。** サーバーはグローバル変数 `IMAGE_LIST`（軽量版の絶対パスの一覧。`IMAGE_LOCK` で保護）を持つ。クライアントに画像のパスは渡さない。`/api/images`・`/api/rescan`・`POST /api/folders` は `{count, indices}` を返し、クライアントは `indices` をシャッフルして（`index.html` の `resetIndices`）`/api/image/<index>` で画像を取得する。番号は再スキャンまで変わってはいけないため、削除した画像は `None` にする（`indices` から外れ、取得すると 404）。再スキャンは一覧を作り直し、それまでの番号はすべて無効になる。
- **表示するフォルダの選択**は `folders.json` に保存する（Git 管理外）。軽量版フォルダからの相対パス（区切りは `/`）で持ち、何も選んでいなければ軽量版フォルダ全体を表示する。軽量版フォルダの外を指すもの（以前の版が保存した絶対パス）は無視する。
- **軽量版**（`light.py`、`convert.py`）：元のディレクトリ構成をそのまま写し、`<軽量版フォルダ>/<変換元のフォルダの名前>/<相対パス>.webp` に保存する。例：`D:\ai\2026-10\0001.png` → `ai/2026-10/0001.png.webp`。元の画像は変更しない。
  - 対応表（DB）は持たない。元の画像 → 軽量版は `light_for`、軽量版 → 元の画像は `source_for` がパスから計算する。元の拡張子を残すのは、`0001.png` と `0001.jpg` を区別し、元の画像の名前に戻せるようにするため。GIF だけは同じ名前でコピーする。
  - 変換元は `source_roots`：`VIEWER_SOURCE_DIRS` と受信フォルダ。ほかの変換元の中にあるフォルダは省く。名前が重なるときと、変換元が軽量版フォルダの中にあるときは `ValueError`。`.` で始まるフォルダとファイルは変換しない（受信フォルダの `.incoming` と `.trash`、macOS の `._*`）。軽量版フォルダが変換元の中にあれば、走査から除く。
  - 軽量版の更新日時を元の画像に合わせ、変換済みかどうかは更新日時の一致で判定する（`is_current`。FAT32 のため 2 秒まで許す）。長辺・画質の設定を変えたことは検知しないので、`--rebuild` で作り直す。
  - 長辺が `LIGHT_MAX_PX` を超える画像だけ縮小して、非可逆の WebP（`LIGHT_QUALITY`）にする。拡大はしない。縮小しない画像は画質を落とさない：PNG・BMP は可逆の WebP（元の画像のほうが小さければ元の画像）、JPEG・WebP・AVIF は元の画像をそのまま使う。画面に拡大して表示されるので、非可逆に圧縮すると細部と色がにじむため（画質を上げても、色の情報を減らす分のにじみは残る）。アニメーションする WebP・AVIF と GIF も、そのまま使う。
  - そのまま使った軽量版は、名前が `.webp` でも中身は JPEG などのことがある。そのため、サーバーは `light.content_type` で中身から Content-Type を決める（形式の判定は `config.image_mimetype`。受信の検証と共通）。名前を元の形式に合わせないのは、変換済みかどうかを、画像を開かずにパスだけで判定するため。
  - 書き込みは `<軽量版フォルダ>/.tmp/` で行ってから `os.replace` で置き換えるため、書きかけの画像を配信することはない。まとめての変換は `ProcessPoolExecutor` で行う。Ctrl+C のときは `pool.shutdown(cancel_futures=True)` で変換中の画像が終わるのを待つ。`wait=False` にすると、残りを取り消す前に `pool` が破棄され、最後まで変換してしまう。
  - `convert.py` は、目印のファイル（`MARKER`）が無く、ほかのファイルが入ったフォルダを軽量版フォルダとして使わない。保存先の設定を誤ったときに、`--clean` で元の画像を消してしまわないため。
  - `--clean` は、変換元のフォルダが 1 つでも見つからない場合は何も消さない（一度も使っていない受信フォルダは除く）。元の画像が 1 枚も残っていない変換元の軽量版も消さない。USB ドライブがマウントされていないときに、全部消してしまわないため。今の変換元にないフォルダも消さず、名前を表示するだけにする。PC で作った軽量版を USB メモリで Raspberry Pi に渡す使い方で、Raspberry Pi の `--clean` が PC の軽量版を消してしまわないため。
  - `server.py` は Pillow を使わない。Pillow を import するのは `convert.py` だけにする。
  - `convert.py` は `server.py` を import してはいけない。`Receiver` を作ると、受信途中の `.part` ファイルを消してしまう。共通の設定とフォルダの走査は `config.py`、パスの対応は `light.py` に置く。`config.py` は `.env` の読み込み以外の副作用を持たない。
- **フォルダ選択**（`/api/browse`）は、軽量版フォルダの中だけを相対パスで閲覧する。
- **Nightdrop からの受信**（`receiver.py`。ルート `/api/health`、`/api/upload` は `server.py`）：
  - 認証：`Authorization: Bearer <VIEWER_UPLOAD_TOKEN>` を `hmac.compare_digest` で比較する。
  - 応答の取り決めは `status` フィールドで、HTTP のステータスコードには `STATUS_HTTP` で対応づける。`saved` / `duplicate` / `deleted` のとき、アプリはその画像を送信済みにする。それ以外のとき、アプリは再送する。この名前はアプリ側と調整せずに変えないこと。
  - 書き込みの流れ：ハッシュを計算しながら `<受信フォルダ>/.incoming/*.part` に書き込む → サイズ・SHA-256・マジックバイトを検証する → ロックを取って `O_EXCL` で重ならない名前を確保する（同名があれば `name (2).ext`）→ `os.replace` → `modified_at`（UNIX エポックのミリ秒）から `os.utime` → SQLite に登録する。残った `.part` ファイルは起動時に消す。
  - 重複判定と削除済みの記録：`data/nightdrop.db` のテーブル `images(sha256 PK, state stored|deleted, ...)`。重複はハッシュだけで判定し、バッチは問わない。API を通さずに受信フォルダへ置かれた画像は DB に入っていない。受信した画像は、次に `convert.py` を実行するまで画面に出ない。
  - ビュアーでの削除（`POST /api/image/<index>/delete`）は、軽量版に対応する元の画像を `<受信フォルダ>/.trash/YYYY-MM-DD/` へ移して軽量版を消し、`state=deleted` で登録（または更新）する。そのため同じ画像を再送されると `deleted` を返す。受信した画像に限らず、表示中のどの画像でも削除できる。元の画像が見つからないときと、変換後に差し替えられているとき（`is_current` でない）は 409 を返し、何も消さない。表示中の画像とは違う画像を消してしまわないため。
  - ログ：`data/upload.log`。タブ区切り（日時、結果、バッチ、ファイル名、sha256、送信元、詳細）。
- **画面**は自己完結した `index.html` 1 枚で、`/images`（`server.py` の `VIEWER_PATH`）で配信する。ルート `/` は「ページが読み込めませんでした」とだけ書いたページ（`NOT_LOADED_PAGE`）を返す。`index.html` の API の URL は `/api/...` の絶対パスで書くこと（相対パスにすると `/images` からの相対になる）。CSS は埋め込み、素の JavaScript で書く（CDN もフレームワークも使わない）。重ねた `.img-slot` を輪のように回して使う（`slots[0]` が一番上に表示中の画像、`slots[1..]` が次以降の画像で、届いたらデコードして下に描いておく）。`nextImage` は `slots[0]` をフェードアウトして `slots[1]` を見せ（`startFade`）、終わったら輪を回して（`finishFade`）最後の枠に先読みする。`slots[1]` がまだ届いていなければ、タップで `pending` を立てる。今の画像を出したままくるくる（`#waiting`）を出し、`slots[1]` が届いたらフェードを始める。くるくるは `placeWaiting` がタップ・スワイプした位置に置き、画像のタップから始まった待ちでなければ画面の真ん中に置く。`pending` の間のタップはくるくるを弾ませるだけで、先へ進めず、ダウンロードも中断しない。途中まで届いた画像を捨てると、待ち時間が延びるだけだから。`showCurrent`（再スキャン、フォルダの適用、削除）も今の画像を出したまま `slots[1]` に読み込む。スライドショー（`autoNext`）は `slots[1]` が届くまで何もしない。`loadSlot` は `fetch` と `AbortController` で 1 枚ずつダウンロードし（前の枠の `loaded` を待つ）、blob URL で表示する。`deleteCurrent` が削除するのは画面に見えている画像（`visibleSlot().index`）で、`indices[cursor]` ではない。守ること：(1) デコードは先読みのとき（`loadSlot`）に行い、タップのときに行わない。タップのたびにデコードの時間だけ遅れるため。(2) フェードの最後に画像を別の枠へ移さない。前の画像が一瞬戻って見えるため。(3) フェードは `slots[1]` が届いてから始める。画像と画像の間に黒い画面が出るため。`resetIndices` / `deleteCurrent` は、新しい画像を表示する前に `cancelTransition` を呼ぶ。

## 守るべきセキュリティ上の制約

- ビュアーのエンドポイント（フォルダの閲覧、フォルダの設定、削除）には、意図して認証を付けていない。信頼できる LAN だけで使う前提。トークンが必要なのは受信と接続確認のエンドポイントだけ。
- 画面から届くフォルダのパス（`/api/browse`、`POST /api/folders`）は、必ず `light.resolve_light` を通し、軽量版フォルダの外を指すものを拒否する。PC のほかのフォルダを閲覧・配信できるようにしないこと。
- `Flask(__name__, static_folder=None)` は意図したもの。プロジェクトのフォルダの静的配信を有効にしないこと（`.git`、`folders.json`、`.env`、`data/` が見えてしまう）。ファイルは明示したルートからだけ配信する。軽量版も `/api/image/<index>` からだけ配信し、ファイル名では配信しない。
- バッチ名はホワイトリスト（`BATCH_PATTERN`）と、受信フォルダの中にあるかの `is_within` の確認の両方で検証する。ファイル名はベース名だけにして、Windows で使えない文字を取り除く。どちらの層も残すこと。
