# CLAUDE.md

このファイルは、このリポジトリのコードを扱うときに Claude Code（claude.ai/code）が従う指針をまとめたものです。

## 概要

LAN 内だけで使う画像ビュアー。PC 上の Flask サーバー（`server.py`）が、ユーザーが選んだローカルのフォルダの画像を、iPad・Android・PC のブラウザで開く 1 ページの画面（`index.html`）に配信する。Android アプリ「Nightdrop」から送られた画像の受信も行う（`receiver.py`）。ビルド手順・テストスイート・リンターの設定はない。依存ライブラリは Flask、任意で waitress、表示用の画像の変換に Pillow（`requirements.txt`。Pillow が無くてもサーバーは動き、元の画像を配信する）。画面の文言・コメント・README は日本語で書く。

## コマンド

主な動作環境は Windows / PowerShell（README のとおり）。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py   # http://127.0.0.1:5000/images（0.0.0.0:5000 で待ち受ける）
```

macOS / Linux では `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python server.py`。`server.py` は waitress を import できればそれを使い、できなければ Flask の開発用サーバーを使う。`python convert.py [--estimate] [--force] [--clean] [--workers N]` は表示用の画像をまとめて変換する（「アーキテクチャ」を参照）。サーバーの起動中にも実行できる。`convert.py` は変換を始める前に、表示用の画像の保存先のドライブの空き容量と、必要な容量の見込みを表示する。見込みは、変換済みの画像が `ESTIMATE_SAMPLE` 枚以上あればその実績の縮小率から、なければその枚数をランダムに選んでメモリ上で変換した縮小率から出す。空き容量が足りない見込みのときは、`--force` が無ければ変換を始めない。`--estimate` は表示だけで終わる。

設定は `server.py` と同じフォルダの `.env` から `config.py` が読み込む（`.env.example` を参照。環境変数で指定した値が優先される）：`VIEWER_UPLOAD_TOKEN`、`VIEWER_LIBRARY_DIR`、`VIEWER_DATA_DIR`、`VIEWER_MAX_UPLOAD_MB`、`VIEWER_HOST`、`VIEWER_PORT`、`VIEWER_PREVIEW_FORMAT`（初期値 `webp` / `jpeg` / 空なら変換しない）、`VIEWER_PREVIEW_QUALITY`（85）、`VIEWER_PREVIEW_DIR`（初期値 `<データフォルダ>/preview`）。トークンが未設定の場合、受信 API は 503 を返す。受信フォルダ（`VIEWER_LIBRARY_DIR`。コードでは `LIBRARY_DIR` / "library" と呼ぶ）の初期値はリポジトリの外の `~/Pictures/Nightdrop`。`~` はホームフォルダに展開し、相対パスは `server.py` のあるフォルダを基準に解決する。

その場での動作確認では、`server.py`・`receiver.py`・`config.py`・`preview.py`・`convert.py`・`index.html` を一時フォルダにコピーし、`VIEWER_LIBRARY_DIR` を一時的なパスにして（指定しないと本物の `~/Pictures/Nightdrop` に書き込む）、そのフォルダで `server.app.test_client()` を使う。サーバーは自分と同じフォルダに `folders.json` と `data/`（`data/preview/` を含む）を書き込むため。`../Nightdrop/tool/flask_integration_test.sh` は、このサーバーの一時的なコピーに対してアプリの結合テストを実行する。

## アーキテクチャ

- **画像は番号で指定する。** サーバーはグローバル変数 `IMAGE_LIST`（絶対パスの一覧。`IMAGE_LOCK` で保護）を持つ。クライアントに画像のパスは渡さない。`/api/images`・`/api/rescan`・`POST /api/folders` は `{count, indices}` を返し、クライアントは `indices` をシャッフルして（`index.html` の `resetIndices`）`/api/image/<index>` で画像を取得する。番号は再スキャンまで変わってはいけないため、受信した画像は一覧の*末尾に追加*し、削除した画像は `None` にする（`indices` から外れ、取得すると 404）。再スキャンは一覧を作り直し、それまでの番号はすべて無効になる。
- **フォルダの設定**は `folders.json` に保存する（Git 管理外。PC 固有の絶対パスが入る）。`scan_images`（`config.py`）は `.` で始まるフォルダを飛ばすので、受信フォルダの中の `.incoming` と `.trash` は表示されない。
- **表示用の画像**（`preview.py`、`convert.py`）：PNG・BMP を WebP か JPEG に変換し、保存先のフォルダに階層を作らずに保存する。`/api/image/<index>` は元の画像の代わりに変換した画像を配信する（`Previews.lookup`）。元の画像は変更しない。
  - ファイル名は（`normcase(realpath)`、`st_mtime_ns`、`st_size`、形式、画質）の SHA-256 の先頭 32 文字（16 進数）。元の画像を差し替えたときや設定を変えたときは、名前が変わるだけで済む。サーバーと `convert.py` は同じ名前を計算しなければならないため、どちらも `config.scan_images` からパスを得る。
  - 変換するのは可逆圧縮の形式（`SOURCE_EXTENSIONS`）だけ。JPEG・WebP・AVIF は小さくならず、GIF はアニメーションが失われる。変換した画像が元の画像より小さくならなかった場合は、変換した画像を残す（変換をやり直さないため）が、配信するのは元の画像。
  - 変換した画像が無いとき、サーバーは元の画像を配信し、その画像をデーモンスレッド 1 本の待ち行列に入れる（`_pending` で重複を防ぐ）。まとめての変換は `convert.py` が `ProcessPoolExecutor` で行い、変換済みの画像は飛ばし、Ctrl+C ですぐ止まる。書き込みは `*.tmp` の名前で行ってから `os.replace` で置き換えるため、書きかけの画像を配信することはない。
  - `convert.py --clean` が消すのは `PREVIEW_NAME` に一致する名前のファイルだけ。設定したフォルダが 1 つでも見つからない場合（USB ドライブがマウントされていないなど）は何も消さない。保存先の設定を誤ったときやドライブが無いときに、ファイルを消してしまわないため。
  - `Previews.lookup` は、送るファイル・Content-Type と一緒に、どちらを送るかとその理由（`SERVED_*`）を返す。`server.py` の `log_image` が、画像を送るたびにそれを `[画像]` の行としてコンソールに出す（変換した画像が送られているかの確認用）。
  - ビュアーで削除すると、変換した画像も消す（ファイル名は元の画像を移動する前に計算する）。
  - `convert.py` は `server.py` を import してはいけない。`Receiver` を作ると、受信途中の `.part` ファイルを消してしまう。共通の設定とフォルダの走査は `config.py` に置く。`config.py` は `.env` の読み込み以外の副作用を持たない。
- **フォルダ選択**（`/api/browse`、`/api/special-folders`）は、サーバーの PC のファイルシステムを閲覧する。よく使うフォルダには受信フォルダを必ず含め、ピクチャ・ダウンロードは Windows のときだけ含める。
- **Nightdrop からの受信**（`receiver.py`。ルート `/api/health`、`/api/upload` は `server.py`）：
  - 認証：`Authorization: Bearer <VIEWER_UPLOAD_TOKEN>` を `hmac.compare_digest` で比較する。
  - 応答の取り決めは `status` フィールドで、HTTP のステータスコードには `STATUS_HTTP` で対応づける。`saved` / `duplicate` / `deleted` のとき、アプリはその画像を送信済みにする。それ以外のとき、アプリは再送する。この名前はアプリ側と調整せずに変えないこと。
  - 書き込みの流れ：ハッシュを計算しながら `<受信フォルダ>/.incoming/*.part` に書き込む → サイズ・SHA-256・マジックバイトを検証する → ロックを取って `O_EXCL` で重ならない名前を確保する（同名があれば `name (2).ext`）→ `os.replace` → `modified_at`（UNIX エポックのミリ秒）から `os.utime` → SQLite に登録する。残った `.part` ファイルは起動時に消す。
  - 重複判定と削除済みの記録：`data/nightdrop.db` のテーブル `images(sha256 PK, state stored|deleted, ...)`。重複はハッシュだけで判定し、バッチは問わない。API を通さずに受信フォルダへ置かれた画像は DB に入っていない。
  - ビュアーでの削除（`POST /api/image/<index>/delete`）は、ファイルを `<受信フォルダ>/.trash/YYYY-MM-DD/` へ移し、`state=deleted` で登録（または更新）する。そのため同じ画像を再送されると `deleted` を返す。受信した画像に限らず、表示中のどの画像でも削除できる。
  - ログ：`data/upload.log`。タブ区切り（日時、結果、バッチ、ファイル名、sha256、送信元、詳細）。
- **画面**は自己完結した `index.html` 1 枚で、`/images`（`server.py` の `VIEWER_PATH`）で配信する。ルート `/` は「ページが読み込めませんでした」とだけ書いたページ（`NOT_LOADED_PAGE`）を返す。`index.html` の API の URL は `/api/...` の絶対パスで書くこと（相対パスにすると `/images` からの相対になる）。CSS は埋め込み、素の JavaScript で書く（CDN もフレームワークも使わない）。重ねた `.img-slot` を輪のように回して使う（`slots[0]` が一番上に表示中の画像、`slots[1..]` が次以降の画像で、届いたらデコードして下に描いておく）。`nextImage` は `slots[0]` をフェードアウトして `slots[1]` を見せ（`startFade`）、終わったら輪を回して（`finishFade`）最後の枠に先読みする。`slots[1]` がまだ届いていなければ、タップで `pending` を立てる。今の画像を出したままくるくる（`#waiting`）を出し、`slots[1]` が届いたらフェードを始める。くるくるは `placeWaiting` がタップ・スワイプした位置に置き、画像のタップから始まった待ちでなければ画面の真ん中に置く。`pending` の間のタップはくるくるを弾ませるだけで、先へ進めず、ダウンロードも中断しない。途中まで届いた画像を捨てると、待ち時間が延びるだけだから。`showCurrent`（再スキャン、フォルダの適用、削除）も今の画像を出したまま `slots[1]` に読み込む。スライドショー（`autoNext`）は `slots[1]` が届くまで何もしない。`loadSlot` は `fetch` と `AbortController` で 1 枚ずつダウンロードし（前の枠の `loaded` を待つ）、blob URL で表示する。`deleteCurrent` が削除するのは画面に見えている画像（`visibleSlot().index`）で、`indices[cursor]` ではない。守ること：(1) デコードは先読みのとき（`loadSlot`）に行い、タップのときに行わない。タップのたびにデコードの時間だけ遅れるため。(2) フェードの最後に画像を別の枠へ移さない。前の画像が一瞬戻って見えるため。(3) フェードは `slots[1]` が届いてから始める。画像と画像の間に黒い画面が出るため。`resetIndices` / `deleteCurrent` は、新しい画像を表示する前に `cancelTransition` を呼ぶ。

## 守るべきセキュリティ上の制約

- ビュアーのエンドポイント（フォルダの閲覧、フォルダの設定、削除）には、意図して認証を付けていない。信頼できる LAN だけで使う前提。トークンが必要なのは受信と接続確認のエンドポイントだけ。
- `Flask(__name__, static_folder=None)` は意図したもの。プロジェクトのフォルダの静的配信を有効にしないこと（`.git`、`folders.json`、`.env`、`data/` が見えてしまう）。ファイルは明示したルートからだけ配信する。変換した画像も `/api/image/<index>` からだけ配信し、ファイル名では配信しない。
- バッチ名はホワイトリスト（`BATCH_PATTERN`）と、受信フォルダの中にあるかの `is_within` の確認の両方で検証する。ファイル名はベース名だけにして、Windows で使えない文字を取り除く。どちらの層も残すこと。
