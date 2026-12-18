# Local Image Viewer

PC内の画像を、同じローカルネットワーク上のiPad・Android端末やPCのブラウザで閲覧する画像ビュアーです。PCでPythonサーバーを起動し、ブラウザからフォルダを選択して使います。

画像はPCから閲覧端末へ直接配信します。アプリには、外部のクラウドサービスへ画像をアップロードする処理はありません。

## 主な機能

- 複数の画像フォルダをブラウザから選択
- サブフォルダ内の画像もまとめて検索
- 画像をシャッフルした順序で表示
- タップ・横スワイプ・「次へ」ボタンで画像を切り替え
- 表示間隔を変更できる自動スライドショー（初期値は1.3秒）
- 選択したフォルダを保存し、次回起動時に読み込み
- 「再読込」ボタンで画像の追加・削除を反映
- 表示中の画像を「削除」ボタンでゴミ箱フォルダへ移動
- PNG・BMP を WebP（または JPEG）に変換した軽い画像で表示し、画像の切り替えを速くする（元の画像はそのまま。後述）
- Androidアプリ「Nightdrop」から画像を無線で受信（後述）

対象の拡張子は `.jpg`、`.jpeg`、`.png`、`.gif`、`.webp`、`.bmp`、`.avif` です。実際に表示できる形式は、閲覧するブラウザの対応状況にも依存します。

## 必要な環境

- サーバー用のPC：Python 3（`pip` と `venv` が利用できる環境）
- Pythonライブラリ：Flask、waitress、Pillow（`requirements.txt`。waitress が無い場合は Flask の開発用サーバーで動作。Pillow が無い場合は画像を変換せず、元の画像のまま表示）
- 閲覧用のブラウザ
- 別端末で閲覧する場合：PCと閲覧端末が通信できるローカルネットワーク

以下はWindows / PowerShell向けの手順です。フォルダ選択には、Windowsのドライブ一覧と「ピクチャ」「ダウンロード」へのショートカットがあります。Raspberry Piで動かす場合は「[Raspberry Piで動かす](#raspberry-piで動かす)」を参照してください。

## 起動方法

リポジトリをダウンロードまたはクローンし、`server.py` があるフォルダでPowerShellを開きます。

初回は仮想環境を作成し、必要なライブラリをインストールします。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

サーバーを起動します。

```powershell
.\.venv\Scripts\python.exe server.py
```

次回以降は、同じフォルダで起動コマンドだけを実行します。停止するときは、起動したPowerShellで `Ctrl+C` を押してください。

### PC自身で開く

ブラウザで [http://127.0.0.1:5000/images](http://127.0.0.1:5000/images) を開きます。`http://127.0.0.1:5000`（末尾の `/images` なし）は「ページが読み込めませんでした」と表示するだけのページです。

### iPad・Androidなどの別端末で開く

1. PCと端末を同じWi-Fiなど、相互に通信できるネットワークへ接続します。
2. PCの別のPowerShellで `ipconfig` を実行し、使用中のWi-FiまたはEthernetのIPv4アドレスを確認します。
3. 端末のブラウザで `http://PCのIPv4アドレス:5000/images` を開きます。

Windowsファイアウォールで許可が必要な場合は、信頼できるプライベートネットワークに限定してください。ルーターのポート開放は不要です。

## 使い方

1. 右上の「☰」から「📁 フォルダ」を開きます。
2. フォルダ名を押して選択します。「▶」を押すと、その下のフォルダを展開できます。
3. 「適用 & 再読込」を押すと、選択したフォルダ以下の画像を読み込みます。
4. 画像をタップまたは横スワイプすると、次の画像へ進みます。メニューが表示されている場合は、最初の操作でメニューを閉じます。
5. 自動で切り替えるには、メニュー内の秒数を設定して「▶ 自動」を押します。「⏹ 停止」で止められます。

フォルダの参照先は、サーバーを起動しているPCです。画像の追加・削除後は「↺ 再読込」を押してください。

## 表示を速くする（WebP への変換）

PNG は画質を落とさない形式のため、1枚が数MBになり、閲覧端末への転送に時間がかかります。サーバーは PNG・BMP を WebP に変換した軽い画像を保存し（保存先は「[変換した画像の保存先](#変換した画像の保存先)」）、閲覧端末にはそちらを送ります。元の画像は変更しません。

### まとめて変換する

画像が多い場合は、先にまとめて変換しておきます。サーバーを起動したままでも実行できます。

```powershell
.\.venv\Scripts\python.exe convert.py --estimate   # 変換せずに、空き容量と必要な容量の見込みだけを表示する
.\.venv\Scripts\python.exe convert.py              # 変換する
```

- 変換を始める前に、保存先のドライブの空き容量と、変換に必要な容量の見込みを表示します。見込みは、画像を20枚試しに変換した結果から計算します（変換済みが20枚以上あれば、その実績から計算します）。空き容量が足りない見込みのときは変換を始めません。それでも変換する場合は `--force` を付けてください。
- 選択中のフォルダ（`folders.json`）の画像を、CPU のコア数だけ並行して変換します。進み具合と残り時間の目安を10秒ごとに表示します。
- 変換済みの画像は飛ばします。`Ctrl+C` で止めても、もう一度実行すると続きから変換します。
- 終わると、元の画像と変換した画像の合計サイズを表示します。

まだ変換していない画像（新しく受信した画像など）は、元の画像をそのまま送り、サーバーが裏で1枚ずつ変換します。2回目からは変換した画像を送ります。

### 変換した画像が送られているか確かめる

サーバーは画像を送るたびに、変換した画像か元の画像かを、サーバーを起動した画面に1行ずつ表示します。

```
[画像] 21:03:15 #1234 変換済み WEBP 0.9MB（元の画像 PNG 5.2MB）  192.168.1.20  0001.png
[画像] 21:03:16 #88 未変換（裏で変換します） PNG 5.1MB  192.168.1.20  0002.png
```

| 表示 | 意味 |
| --- | --- |
| `変換済み` | 変換した画像を送った。括弧の中は元の画像の形式とサイズ |
| `未変換（裏で変換します）` | まだ変換していないので元の画像を送った。次からは変換した画像を送る |
| `元の画像（変換しても小さくならない）` | 変換しても小さくならなかったので、元の画像を送った |
| `元の画像（変換しない形式）` | JPEG・WebP・AVIF・GIF なので変換しない |
| `元の画像（変換が無効。理由はサーバー起動時の表示）` | Pillow が入っていない、または `VIEWER_PREVIEW_FORMAT` が空 |
| 末尾の `304（ブラウザが手元に持っている画像を使う）` | 閲覧端末のブラウザが前に受け取った画像を使い、画像そのものは送っていない |

行の後ろの2つは、閲覧端末の IP アドレスと元の画像のファイル名です。

### 設定

`.env` で変更できます。変更後はサーバーを再起動してください。

| 設定 | 初期値 | 内容 |
| --- | --- | --- |
| `VIEWER_PREVIEW_FORMAT` | `webp` | 変換先の形式。`webp` か `jpeg`。空にすると変換しない |
| `VIEWER_PREVIEW_QUALITY` | `85` | 画質（1〜100）。大きいほどきれいで、ファイルも大きい。空にするとサーバーが起動しないため、数値を書く |
| `VIEWER_PREVIEW_DIR` | `VIEWER_DATA_DIR` の下の `preview` | 変換した画像の保存先。空にすると初期値 |

- WebP は JPEG より小さくなりやすい一方、変換には数倍の時間がかかります。変換を早く終わらせたい場合は `jpeg` にしてください。
- 透明な部分がある画像は、WebP では透明のまま、JPEG では黒い背景（ビュアーの背景色）に重ねて保存します。
- JPEG・WebP・AVIF の画像はすでに圧縮されているため変換しません。GIF もアニメーションが止まるため変換しません。変換しても小さくならなかった画像は、元の画像を送ります。

### 変換した画像の保存先

`VIEWER_PREVIEW_DIR` が空のときは、`VIEWER_DATA_DIR` の下の `preview` に保存します。`server.py` を `C:\Users\<名前>\local-image-viewer` に置いた場合の例です。

| `.env` の設定 | 保存先 |
| --- | --- |
| `VIEWER_DATA_DIR=data`（`.env.example` のまま。行が無い場合も同じ）、`VIEWER_PREVIEW_DIR` は空 | `C:\Users\<名前>\local-image-viewer\data\preview` |
| `VIEWER_DATA_DIR=D:\viewer-data`、`VIEWER_PREVIEW_DIR` は空 | `D:\viewer-data\preview` |
| `VIEWER_PREVIEW_DIR=D:\preview` | `D:\preview` |

- 保存先のフォルダは、サーバーか `convert.py` を起動したときに作成します。
- 実際の保存先は、サーバーの起動時と `convert.py` の実行時に「表示用の画像: WEBP（画質85）に変換して `<保存先>` に保存」と表示します。
- `~` はホームフォルダに置き換わり、相対パスは `server.py` のあるフォルダが基準です。`VIEWER_DATA_DIR` を空にすると `server.py` のあるフォルダそのものになり、変換した画像は `server.py` と同じ階層の `preview` に保存されます。
- 変換した画像は1枚あたり元の画像より小さくなりますが、画像が多いと合計で数GB以上になります。`convert.py --estimate` で保存先のドライブの空き容量を確認し、足りなければ `VIEWER_PREVIEW_DIR` に空きの多いドライブを指定してください。Raspberry Pi で USB ドライブに置く例は「[Raspberry Piで動かす](#raspberry-piで動かす)」を参照してください。

### 変換した画像の管理

- 形式・画質を変えたときや、元の画像を差し替えたときは、別の画像として作り直します。古い画像は `convert.py --clean` で消せます（選択中のフォルダの画像に当たらない変換済みの画像を消します）。選択中のフォルダが1つでも見つからない場合は、USBドライブが外れているときなどに全部消してしまわないよう、何も消しません。
- ビュアーで画像を削除すると、変換した画像も消えます。

## Nightdropからの画像受信

Androidアプリ「Nightdrop」から送られた画像を、送信の単位（バッチ）ごとのフォルダに保存します。

### 設定

`.env.example` を `.env` にコピーし、`VIEWER_UPLOAD_TOKEN` に Nightdrop と共有するトークンを設定してサーバーを再起動します。未設定の場合、受信は無効です。

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

| 設定 | 初期値 | 内容 |
| --- | --- | --- |
| `VIEWER_UPLOAD_TOKEN` | なし | 共有トークン |
| `VIEWER_LIBRARY_DIR` | `~/Pictures/Nightdrop` | 受信画像の保存先（受信フォルダ） |
| `VIEWER_DATA_DIR` | `data` | 重複判定DB（`nightdrop.db`）、受信ログ（`upload.log`）、変換した画像（`preview`）の保存先 |
| `VIEWER_MAX_UPLOAD_MB` | `50` | 1枚あたりの上限サイズ |
| `VIEWER_HOST` / `VIEWER_PORT` | `0.0.0.0` / `5000` | 待ち受けアドレスとポート |

`~` はホームフォルダに置き換わります。受信フォルダの初期値は、Windows では `C:\Users\<名前>\Pictures\Nightdrop`、Raspberry Pi では `/home/<ユーザー>/Pictures/Nightdrop` で、無ければ起動時に作成します。Windows でピクチャを OneDrive に同期している場合、実際のピクチャとは別の場所になるため、必要に応じて指定してください。

相対パスは `server.py` のあるフォルダが基準です。環境変数で指定した値は `.env` より優先されます。

### 受信した画像の閲覧

「📁 フォルダ」の「受信フォルダ（Nightdrop）」を選ぶと、すべてのバッチが表示対象になります。「▶」で展開すると、バッチのフォルダを個別に選べます。

閲覧対象のフォルダに届いた画像は、再起動なしで一覧に追加されます。ページの再読み込みか「↺ 再読込」で表示に反映されます。

### 削除

メニューの「🗑 削除」で、表示中の画像を `受信フォルダ/.trash/日付/` へ移動します。完全には削除されないため、戻す場合はファイルを元のフォルダへ移してください。削除した画像が Nightdrop から再送されても保存しません。`.trash` のように `.` で始まるフォルダは表示対象外です。

### API（Nightdrop向け）

どちらも `Authorization: Bearer <トークン>` ヘッダーが必要です。

| API | 内容 |
| --- | --- |
| `GET /api/health` | 接続確認。トークンが正しければ `200 {"status": "ok"}` |
| `POST /api/upload` | `multipart/form-data` で1枚送信 |

`POST /api/upload` の送信項目は次のとおりです。

| 項目 | 必須 | 内容 |
| --- | --- | --- |
| `file` | 必須 | 画像ファイル |
| `batch` | 必須 | バッチ名（例：`2026-10-03`）。英数字・日本語・`_`・`-` のみ、64文字以内 |
| `sha256` | 必須 | ファイル内容のSHA-256（16進数64文字） |
| `filename` | 任意 | 元のファイル名。省略時は `file` のファイル名 |
| `modified_at` | 任意 | 元の更新日時（UNIXエポックのミリ秒） |

返事はJSONの `status` で区別します。

| `status` | HTTP | 意味 | アプリ側の扱い |
| --- | --- | --- | --- |
| `saved` | 201 | 保存した | 送信済み |
| `duplicate` | 200 | 同じ画像を受け取り済み | 送信済み |
| `deleted` | 200 | ビュワーで削除済みのため保存しない | 送信済み |
| `invalid` | 400 | バッチ名・ファイル名・ハッシュ値などが不正 | 再送 |
| `unauthorized` | 401 | トークンが無い・違う | 再送 |
| `too_large` | 413 | サイズ超過 | 再送 |
| `corrupted` | 422 | ハッシュ値が一致しない・画像でない・通信が途中で切れた | 再送 |
| `error` | 500 / 503 | サーバーエラー（503はトークン未設定） | 再送 |

受信処理の仕様は次のとおりです。

- 重複は SHA-256 で判定します。別のバッチ名で送られても二重に保存しません。
- 同じ名前のファイルがある場合は `名前 (2).jpg` のように別名で保存します。
- 受信中は `受信フォルダ/.incoming/` に書き込み、検証後にバッチのフォルダへ移します。失敗したファイルは受信フォルダに残りません。
- 受信結果は `data/upload.log` にタブ区切り（日時・結果・バッチ・ファイル名・ハッシュ値・送信元・詳細）で記録します。

### 常駐させる

画面を出さずに `server.py` を起動し続けるよう、OSのサービスとして登録します。

Windows では NSSM や Servy で、プログラムに `.venv\Scripts\python.exe`、引数に `server.py`、作業フォルダに `server.py` のあるフォルダを指定します。

Raspberry Pi などの Linux では systemd を使います。手順は「[常駐させる（systemd）](#常駐させるsystemd)」を参照してください。

## Raspberry Piで動かす

Raspberry Pi OS で、USBドライブ上の画像を表示し、Nightdropから受け取った画像も同じUSBドライブに保存する手順です。例では、USBドライブ（FAT32）を `/mnt/usb` にマウントし、受信フォルダを `/mnt/usb/ai/NightDrop` にします。パスとユーザー名は環境に合わせて読み替えてください。

### USBドライブをマウントする

`lsblk -f` で、USBドライブ（`sda1` など）の `FSTYPE` と `UUID` を確認します。`mmcblk0` はSDカードなので触らないでください。データが入っているドライブはフォーマットしないでください。

起動時に自動でマウントされるよう、`/etc/fstab` に追記します。

```sh
sudo mkdir -p /mnt/usb
sudo cp /etc/fstab /etc/fstab.bak
sudo nano /etc/fstab
```

FAT32の場合の例です。`UUID` は `lsblk -f` の値、`uid` と `gid` は `id -u` と `id -g` の値に置き換えます。

```
UUID=XXXX-XXXX  /mnt/usb  vfat  defaults,nofail,x-systemd.device-timeout=10s,uid=1000,gid=1000,umask=022,utf8,time_offset=540  0  0
```

| オプション | 内容 |
| --- | --- |
| `nofail`、`x-systemd.device-timeout=10s` | USBドライブが無くても、Raspberry Piの起動を止めない |
| `uid`、`gid`、`umask=022` | FAT32はファイルの所有者を持たないため、サーバーを動かすユーザーの持ち物として扱う。受信した画像の保存と、ゴミ箱への移動に必要 |
| `utf8` | 日本語のファイル名を扱う |
| `time_offset=540` | 更新日時を日本時間として扱い、WindowsやMacで見たときに9時間ずれないようにする |

```sh
sudo systemctl daemon-reload
sudo mount -a
findmnt /mnt/usb
```

USBドライブを抜くときは、サーバーを止めて `sudo umount /mnt/usb` を実行してから抜いてください。FAT32は更新日時を2秒単位で記録するため、受信した画像の更新日時は最大1秒ずれます。

### セットアップと起動

```sh
sudo apt install -y git python3-venv
git clone https://github.com/hungrykirby/local-image-viewer.git
cd local-image-viewer
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Raspberry Pi OS では、`pip` でシステム全体にライブラリを入れることが禁止されているため、仮想環境（`.venv`）を使います。

`.env` で、トークンと受信フォルダを設定します。トークンは `.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"` で生成できます。

```
VIEWER_UPLOAD_TOKEN=<生成したトークン>
VIEWER_LIBRARY_DIR=/mnt/usb/ai/NightDrop
```

受信フォルダをUSBドライブに置くと、SDカードの容量を使わずに済み、削除した画像も同じドライブ内の `.trash` へ移すだけで済みます。重複判定DBと受信ログ（`data/`）は小さいため、SDカード上のままで構いません。

表示用に変換した画像（[表示を速くする](#表示を速くするwebp-への変換)）は合計で数GB以上になるため、USBドライブに置きます。閲覧対象のフォルダの中に置く場合も表示対象にならないよう、`.` で始まるフォルダ名にします。

```
VIEWER_PREVIEW_DIR=/mnt/usb/.preview
```

Raspberry Pi 3 では、画像が多いとまとめての変換に数時間かかります。SSHの接続が切れても止まらないよう、次のように実行します。メモリが足りない場合は `--workers 2` を付けて、同時に変換する数を減らしてください。

```sh
nohup .venv/bin/python convert.py > convert.log 2>&1 &
tail -f convert.log   # 進み具合を見る（Ctrl+C で見るのをやめても変換は続く）
```

```sh
.venv/bin/python server.py
```

閲覧端末からは `http://<Raspberry PiのIPアドレス>:5000/images` を開きます。IPアドレスは `hostname -I` で確認できます。フォルダ選択の一覧は `/` から始まるため、`mnt` → `usb` と展開して画像フォルダを選びます。

### 常駐させる（systemd）

`/etc/systemd/system/local-image-viewer.service` を作成します。`<ユーザー>` と `server.py` のあるフォルダは環境に合わせて変更してください。

```ini
[Unit]
Description=Local Image Viewer
After=network-online.target
Wants=network-online.target
# USBドライブのマウント後に起動する。マウントできなければ起動しない
RequiresMountsFor=/mnt/usb

[Service]
User=<ユーザー>
WorkingDirectory=/home/<ユーザー>/local-image-viewer
ExecStart=/home/<ユーザー>/local-image-viewer/.venv/bin/python server.py
Environment=PYTHONUNBUFFERED=1
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now local-image-viewer
journalctl -u local-image-viewer -f   # ログを見る
```

- `RequiresMountsFor` が無いと、USBドライブのマウント前にサーバーが起動し、画像が0枚になることがあります。
- Raspberry Pi OS（Bookworm以降）には既定の `pi` ユーザーが無いため、`User` には自分のユーザー名を指定します。
- `PYTHONUNBUFFERED=1` は、起動時のメッセージをすぐに `journalctl` へ出すための指定です。

## ファイル構成とローカル設定

| ファイル | 内容 |
| --- | --- |
| `server.py` | Flaskサーバー、画像配信、APIのルーティング |
| `config.py` | `.env` の設定、選択フォルダの保存、フォルダ内の画像の検索 |
| `preview.py` | 表示用の軽い画像（WebP / JPEG）への変換と保存 |
| `convert.py` | 表示用の軽い画像をまとめて作るスクリプト |
| `receiver.py` | Nightdropからの受信（保存・重複判定・削除済み管理・ログ） |
| `requirements.txt` | 必要なPythonライブラリ |
| `.env.example` | 設定のサンプル。`.env` にコピーして使う |
| `index.html` | ブラウザ画面、スライドショー、フォルダ選択 |
| `.gitignore` | ローカル設定や一時ファイルのGit除外設定 |
| `folders.json` | 選択した画像フォルダの保存先。設定時に自動生成され、Git管理から除外 |
| `data/` | 重複判定DB、受信ログ、表示用に変換した画像（`data/preview/`）の保存先（初期値）。Git管理から除外 |

`folders.json` にはPC固有の絶対パスが保存されます。公開リポジトリには追加しないでください。仮想環境、Pythonのキャッシュ、`.env` などもGit管理から除外しています。

画像ファイルをリポジトリへコピーする必要はありません。PC上の元のフォルダを画面から選択してください。プロジェクト内に画像を置いた場合、画像自体は現在の `.gitignore` では除外されません。

## 利用するネットワークについて

このアプリは、信頼できるローカルネットワークでの利用を想定しています。**画像の受信API以外に認証機能はありません。インターネットへ公開しないでください。**

サーバーはポート `5000` で、PCのすべてのネットワークインターフェースからの接続を待ち受けます。接続できる端末からは、PCのフォルダ一覧の閲覧、対象フォルダの変更、画像の取得、画像のゴミ箱フォルダへの移動が可能です。

プロジェクト全体の静的配信は無効にしています。`.git` や `folders.json` の直接配信は行いませんが、選択したフォルダのパスは画面表示用のAPIで返します。

## 困ったとき

| 状況 | 確認すること |
| --- | --- |
| `python` が見つからない | Python 3のインストールとPATH設定を確認し、PowerShellを開き直してください。 |
| `No module named flask` と表示される | 上記のFlaskインストールを実行し、`.venv` 内のPythonで起動してください。 |
| Raspberry Piの再起動後に画像が0枚になる | `findmnt /mnt/usb` でUSBドライブがマウントされているか、サービスに `RequiresMountsFor=/mnt/usb` を書いたかを確認してください。 |
| Nightdropの接続確認が失敗する | `.env` の `VIEWER_UPLOAD_TOKEN` とアプリのトークンが一致しているか、サーバーを再起動したかを確認し、`data/upload.log` を見てください。 |
| PCでは開けるが別端末では開けない | PCのIPv4アドレス、ファイアウォール、端末間の通信を制限するゲストWi-Fiなどの設定を確認してください。 |
| 画像が表示されない | 選択フォルダ、対応拡張子、PCからファイルを読み取れるかを確認し、「再読込」を押してください。 |
| 特定の形式だけ表示されない | 閲覧しているブラウザが、その画像形式に対応しているか確認してください。 |
| 画像の切り替えが遅い | `convert.py` で表示用の画像をまとめて作ってください。サーバー起動時の「表示用の画像」の表示で変換が有効か、画像ごとの `[画像]` の行で変換した画像が送られているかを確認できます。 |
| 表示用の画像が作られない | Pillow を入れたか（`pip install -r requirements.txt`）、`.env` の `VIEWER_PREVIEW_FORMAT` が `webp` か `jpeg` かを確認してください。 |
