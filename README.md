# Local Image Viewer

PC内の画像を、同じローカルネットワーク上のiPad・Android端末やPCのブラウザで閲覧する画像ビュアーです。PCでPythonサーバーを起動し、ブラウザで見るフォルダを選んで使います。元の画像はファイルが大きいため、先に変換スクリプトで軽量版を作り、ビュアーには軽量版だけを表示します。

画像はPCから閲覧端末へ直接配信します。アプリには、外部のクラウドサービスへ画像をアップロードする処理はありません。

## 主な機能

- 画像を画面に合わせて縮小し、WebP に変換した軽量版で表示（元の画像はそのまま。後述）
- 軽量版は元のディレクトリ構成のまま保存し、表示するフォルダをブラウザから選択
- サブフォルダ内の画像もまとめて表示
- 画像をシャッフルした順序で表示
- タップ・横スワイプ・「次へ」ボタンで画像を切り替え
- 表示間隔を変更できる自動スライドショー（初期値は1.3秒）
- 選択したフォルダを保存し、次回起動時に読み込み
- 「再読込」ボタンで画像の追加・削除を反映
- 表示中の画像を「削除」ボタンでゴミ箱フォルダへ移動
- Androidアプリ「Nightdrop」から画像を無線で受信（後述）

対象の拡張子は `.jpg`、`.jpeg`、`.png`、`.gif`、`.webp`、`.bmp`、`.avif` です。長辺が大きい画像は縮小した WebP に変換し、小さい画像は画質を落とさずに表示します（後述）。`.avif` の変換には、AVIF に対応した Pillow が必要です。

## 必要な環境

- サーバー用のPC：Python 3（`pip` と `venv` が利用できる環境）
- Pythonライブラリ：Flask、waitress、Pillow（`requirements.txt`。waitress が無い場合は Flask の開発用サーバーで動作。Pillow は `convert.py` だけが使用）
- 閲覧用のブラウザ
- 別端末で閲覧する場合：PCと閲覧端末が通信できるローカルネットワーク

以下はWindows / PowerShell向けの手順です。Raspberry Piで動かす場合は「[Raspberry Piで動かす](#raspberry-piで動かす)」を参照してください。

## 起動方法

リポジトリをダウンロードまたはクローンし、`server.py` があるフォルダでPowerShellを開きます。

初回は仮想環境を作成し、必要なライブラリをインストールします。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`.env.example` を `.env` にコピーし、`VIEWER_SOURCE_DIRS` に元の画像のフォルダを書いて、軽量版を作ります。詳しくは「[軽量版を作る](#軽量版を作るconvertpy)」を参照してください。

```powershell
.\.venv\Scripts\python.exe convert.py
```

サーバーを起動します。

```powershell
.\.venv\Scripts\python.exe server.py
```

次回以降は、同じフォルダで起動コマンドだけを実行します。画像を追加したときは、もう一度 `convert.py` を実行します。停止するときは、起動したPowerShellで `Ctrl+C` を押してください。

### PC自身で開く

ブラウザで [http://127.0.0.1:5000/images](http://127.0.0.1:5000/images) を開きます。`http://127.0.0.1:5000`（末尾の `/images` なし）は「ページが読み込めませんでした」と表示するだけのページです。

### iPad・Androidなどの別端末で開く

1. PCと端末を同じWi-Fiなど、相互に通信できるネットワークへ接続します。
2. PCの別のPowerShellで `ipconfig` を実行し、使用中のWi-FiまたはEthernetのIPv4アドレスを確認します。
3. 端末のブラウザで `http://PCのIPv4アドレス:5000/images` を開きます。

Windowsファイアウォールで許可が必要な場合は、信頼できるプライベートネットワークに限定してください。ルーターのポート開放は不要です。

## 使い方

1. 最初は、軽量版がある画像をすべて表示します。見るフォルダを絞るには、右上の「☰」から「📁 フォルダ」を開きます。
2. フォルダ名を押して選択します。「▶」を押すと、その下のフォルダを展開できます。
3. 「適用 & 再読込」を押すと、選択したフォルダ以下の画像を読み込みます。何も選ばずに押すと、すべて表示します。
4. 画像をタップまたは横スワイプすると、次の画像へ進みます。メニューが表示されている場合は、最初の操作でメニューを閉じます。
5. 自動で切り替えるには、メニュー内の秒数を設定して「▶ 自動」を押します。「⏹ 停止」で止められます。

選べるのは、軽量版フォルダの中のフォルダです。画像を追加したときは、PCで `convert.py` を実行してから「↺ 再読込」を押してください。

## 軽量版を作る（convert.py）

元の画像は1枚が数MBになり、閲覧端末への転送に時間がかかります。`convert.py` で縮小・変換した軽量版を作り、ビュアーには軽量版だけを表示します。**変換していない画像は、ビュアーに出ません。** 元の画像は変更しません。

### 変換する

`.env` の `VIEWER_SOURCE_DIRS` に、元の画像のフォルダを書きます。複数あるときは、Windows では `;`、Raspberry Pi などでは `:` で区切ります。Nightdrop の受信フォルダは、書かなくても対象になります。

```
VIEWER_SOURCE_DIRS=D:\ai;E:\photos
```

```powershell
.\.venv\Scripts\python.exe convert.py --estimate      # 変換せずに、空き容量と必要な容量の見込みだけを表示する
.\.venv\Scripts\python.exe convert.py D:\ai\2026-10    # このフォルダの中だけを変換する（画質を確かめたいとき）
.\.venv\Scripts\python.exe convert.py                 # 全部変換する
```

変換が終わったら、ビュアーの「↺ 再読込」を押すと表示に反映されます。サーバーを起動したままでも実行できます。

- 画像を追加・差し替えたときは、もう一度 `convert.py` を実行します。変換済みの画像は飛ばすので、`Ctrl+C` で止めても続きから変換します。
- 変換を始める前に、保存先の空き容量と必要な容量の見込みを表示します。見込みは、画像を20枚試しに変換した結果から計算します（変換済みが20枚以上あれば、その実績から計算します）。足りない見込みのときは変換を始めません。それでも変換する場合は `--force` を付けてください。
- CPU のコア数だけ並行して変換します。`--workers 2` のように減らせます。
- 変換できなかった画像（壊れているなど）は、警告を表示して飛ばします。

### 変換の内容

| 元の画像 | 軽量版 |
| --- | --- |
| 元の画像 | 長辺が 2752px を超える | 長辺が 2752px 以下 |
| --- | --- | --- |
| PNG・BMP | 長辺 2752px に縮小した WebP（画質 `VIEWER_LIGHT_QUALITY`） | 画質を落とさない WebP（可逆圧縮）。元の画像のほうが小さければ、そのままコピー |
| JPEG・WebP・AVIF | 長辺 2752px に縮小した WebP（画質 `VIEWER_LIGHT_QUALITY`） | そのままコピー |
| GIF、アニメーションする WebP・AVIF | そのままコピー（変換すると動きが止まるため） | そのままコピー |

2752px は13インチの iPad Pro の画面の長辺です。ビュアーは画像全体を画面に収めて表示するため、iPad では縮小が原因でぼけることはありません。

長辺が 2752px 以下の画像は、画面に拡大して表示されます。画質を落として圧縮すると、拡大したときに細部と色がにじんで見えるため、画質を落としません。その分、小さい PNG の軽量版は元の PNG の7割ほどの大きさになります。可逆圧縮の WebP への変換は、画質を落とす変換より数倍の時間がかかります。

### 保存先とファイル名

元のディレクトリ構成をそのまま写します。`VIEWER_SOURCE_DIRS` に書いたフォルダの名前が、軽量版フォルダの直下のフォルダになります。

```
D:\ai\2026-10\0001.png  →  <軽量版フォルダ>\ai\2026-10\0001.png.webp
```

- 名前が同じフォルダ（`D:\ai` と `E:\ai` など）は一緒に指定できません。どちらかの名前を変えてください。
- そのままコピーした画像も、名前は `0001.jpg.webp` のように `.webp` で終わります。中身は元の形式（JPEG など）のままで、サーバーは中身の形式に合わせて送ります。
- 元の画像が差し替えられたかどうかは、更新日時で判定します。
- 元のフォルダの名前や場所を変えると、ビュアーで選んだフォルダが見つからなくなったり、変換し直しになったりします。

### 設定

`.env` で変更できます。変更後はサーバーを再起動してください。

| 設定 | 初期値 | 内容 |
| --- | --- | --- |
| `VIEWER_SOURCE_DIRS` | なし | 元の画像のフォルダ |
| `VIEWER_LIGHT_DIR` | `VIEWER_DATA_DIR` の下の `light` | 軽量版フォルダ（軽量版の保存先）。空のフォルダか、まだないフォルダを指定する |
| `VIEWER_LIGHT_MAX_PX` | `2752` | 長辺の上限（ピクセル） |
| `VIEWER_LIGHT_QUALITY` | `85` | WebP の画質（1〜100）。大きいほどきれいで、ファイルも大きい |

- 長辺・画質を変えたときは、`convert.py --rebuild` で変換済みの画像も作り直してください。付けないと、変更後に追加した画像にだけ反映されます。
- 画像が多いと、軽量版は合計で数GB以上になります。保存先のドライブの空きが足りなければ、`VIEWER_LIGHT_DIR` に空きの多いドライブのフォルダを指定してください。

### 元の画像がなくなった軽量版を消す

ビュアーの「🗑 削除」で消した画像は、軽量版も消えます。エクスプローラーなどで元の画像を消した場合、軽量版は残って表示され続けます。`convert.py --clean` で消してください。

`VIEWER_SOURCE_DIRS` からフォルダを外した場合も軽量版は残りますが、`--clean` では消えません（別のPCで作った軽量版を消してしまわないため）。`convert.py` がフォルダの名前を表示するので、不要なら軽量版フォルダから手で削除してください。

USBドライブが外れているときに全部消してしまわないよう、変換元のフォルダが見つからない場合は何も消しません。フォルダはあっても元の画像が1枚も残っていない場合は、そのフォルダの軽量版を消しません。

### 自動で変換する

Windows ではタスク スケジューラで、プログラムに `.venv\Scripts\python.exe`、引数に `convert.py`、開始（作業フォルダ）に `server.py` のあるフォルダを指定します。

Raspberry Pi などの Linux では `crontab -e` に書きます。`flock -n` は、前の変換が終わっていないときに重ねて始めないための指定です。

```
*/30 * * * * cd /home/<ユーザー>/local-image-viewer && flock -n /tmp/convert.lock .venv/bin/python convert.py > convert.log 2>&1
```

### 以前の版から移行する

以前の版は、画面で選んだフォルダの元の画像を表示し、変換した画像を `data/preview`（`VIEWER_PREVIEW_DIR`）に保存していました。

1. `.env` に `VIEWER_SOURCE_DIRS` を追加します。以前選んでいたフォルダは `folders.json` で確認できます。
2. `convert.py` を実行し、サーバーを再起動します。
3. 必要なら、画面の「📁 フォルダ」で表示するフォルダを選び直します。
4. `.env` の `VIEWER_PREVIEW_` で始まる設定と、以前の変換した画像のフォルダは使わないので、削除して構いません。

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
| `VIEWER_DATA_DIR` | `data` | 重複判定DB（`nightdrop.db`）、受信ログ（`upload.log`）、軽量版（`light`）の保存先 |
| `VIEWER_MAX_UPLOAD_MB` | `50` | 1枚あたりの上限サイズ |
| `VIEWER_HOST` / `VIEWER_PORT` | `0.0.0.0` / `5000` | 待ち受けアドレスとポート |

`~` はホームフォルダに置き換わります。受信フォルダの初期値は、Windows では `C:\Users\<名前>\Pictures\Nightdrop`、Raspberry Pi では `/home/<ユーザー>/Pictures/Nightdrop` で、無ければ起動時に作成します。Windows でピクチャを OneDrive に同期している場合、実際のピクチャとは別の場所になるため、必要に応じて指定してください。

相対パスは `server.py` のあるフォルダが基準です。環境変数で指定した値は `.env` より優先されます。

### 受信した画像の閲覧

受信した画像は、`convert.py` を実行して「↺ 再読込」を押すと表示されます。毎回実行する手間を省くには「[自動で変換する](#自動で変換する)」を参照してください。

「📁 フォルダ」に受信フォルダの名前（初期値は `Nightdrop`）が出ます。選ぶとすべてのバッチが表示対象になり、「▶」で展開するとバッチのフォルダを個別に選べます。受信フォルダが `VIEWER_SOURCE_DIRS` のフォルダの中にある場合は、そのフォルダの下に出ます。

### 削除

メニューの「🗑 削除」で、表示中の画像の元の画像を `受信フォルダ/.trash/日付/` へ移動し、軽量版を消します。完全には削除されないため、戻す場合はファイルを元のフォルダへ移してください。削除した画像が Nightdrop から再送されても保存しません。`.trash` のように `.` で始まるフォルダは変換の対象外です。

元の画像が見つからないとき（USBドライブが外れているなど）と、変換後に差し替えられているときは、削除できません。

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

元の画像のフォルダと、軽量版（[軽量版を作る](#軽量版を作るconvertpy)）の保存先も設定します。軽量版は合計で数GB以上になるため、USBドライブに置きます。

```
VIEWER_SOURCE_DIRS=/mnt/usb/ai
VIEWER_LIGHT_DIR=/mnt/usb/light
```

この例では受信フォルダが `/mnt/usb/ai` の中にあるので、受信した画像も `ai` の下に出ます。

Raspberry Pi 3 では、画像が多いと最初の変換に数時間かかります。SSHの接続が切れても止まらないよう、次のように実行します。メモリが足りない場合は `--workers 2` を付けて、同時に変換する数を減らしてください。

```sh
nohup .venv/bin/python convert.py > convert.log 2>&1 &
tail -f convert.log   # 進み具合を見る（Ctrl+C で見るのをやめても変換は続く）
```

```sh
.venv/bin/python server.py
```

閲覧端末からは `http://<Raspberry PiのIPアドレス>:5000/images` を開きます。IPアドレスは `hostname -I` で確認できます。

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

### PCで変換してUSBメモリで渡す

Raspberry Pi での変換は時間がかかるため、PCで軽量版を作り、軽量版だけを入れたUSBメモリをRaspberry Piに挿す方法もあります。元の画像はPCに置いたままで構いません。例では、USBメモリがPCで `E:`、Raspberry Piで `/mnt/usb` になるものとします。

| 機器 | `.env` の設定 |
| --- | --- |
| PC | `VIEWER_SOURCE_DIRS=D:\ai`、`VIEWER_LIGHT_DIR=E:\light` |
| Raspberry Pi | `VIEWER_LIGHT_DIR=/mnt/usb/light`（`VIEWER_SOURCE_DIRS` は空のまま） |

1. PCにUSBメモリを挿し、`convert.py` を実行します。2回目からは、追加・差し替えた画像だけを変換します。
2. PCでUSBメモリを安全に取り外し、Raspberry Piに挿し替えます。

```sh
sudo systemctl stop local-image-viewer && sudo umount /mnt/usb
# ここでUSBメモリを挿し替える
sudo mount /mnt/usb && sudo systemctl start local-image-viewer
```

- 元の画像がRaspberry Piに無いため、ビュアーの「🗑 削除」は使えません。PCで元の画像を消し、`convert.py --clean` を実行してください。Raspberry Piで削除もしたい場合は、元の画像もUSBメモリに入れ、「[セットアップと起動](#セットアップと起動)」の例のように両方のフォルダを設定します。
- Raspberry PiでNightdropから受信する場合、受信した画像はRaspberry Piで `convert.py` を実行すると表示されます。PCでも受信しているときは、受信フォルダの名前をPCと別にしてください。同じ名前だと、軽量版が同じフォルダに混ざります。
- 新しくフォーマットするなら exFAT を勧めます。FAT32 は1つのフォルダに入るファイルの数に上限（約65,000。名前が長いほど減る）があります。exFAT の場合、`/etc/fstab` は次のように書きます。

```
UUID=XXXX-XXXX  /mnt/usb  exfat  defaults,nofail,x-systemd.device-timeout=10s,uid=1000,gid=1000,umask=022  0  0
```

## ファイル構成とローカル設定

| ファイル | 内容 |
| --- | --- |
| `server.py` | Flaskサーバー、画像配信、APIのルーティング |
| `config.py` | `.env` の設定、選択フォルダの保存、フォルダ内の画像の検索 |
| `convert.py` | 元の画像から軽量版を作るスクリプト |
| `light.py` | 元の画像と軽量版の対応（`server.py` と `convert.py` が使う） |
| `receiver.py` | Nightdropからの受信（保存・重複判定・削除済み管理・ログ） |
| `requirements.txt` | 必要なPythonライブラリ |
| `.env.example` | 設定のサンプル。`.env` にコピーして使う |
| `index.html` | ブラウザ画面、スライドショー、フォルダ選択 |
| `.gitignore` | ローカル設定や一時ファイルのGit除外設定 |
| `folders.json` | 画面で選択したフォルダの保存先。設定時に自動生成され、Git管理から除外 |
| `data/` | 重複判定DB、受信ログ、軽量版の画像（`data/light/`）の保存先（初期値）。Git管理から除外 |

`folders.json` と `.env` には、PCのフォルダの名前やパスが入ります。公開リポジトリには追加しないでください。仮想環境、Pythonのキャッシュ、`.env` などもGit管理から除外しています。

画像ファイルをリポジトリへコピーする必要はありません。元のフォルダを `VIEWER_SOURCE_DIRS` に書いてください。プロジェクト内に画像を置いた場合、画像自体は現在の `.gitignore` では除外されません。

## 利用するネットワークについて

このアプリは、信頼できるローカルネットワークでの利用を想定しています。**画像の受信API以外に認証機能はありません。インターネットへ公開しないでください。**

サーバーはポート `5000` で、PCのすべてのネットワークインターフェースからの接続を待ち受けます。接続できる端末からは、軽量版フォルダの中のフォルダ一覧の閲覧、表示するフォルダの変更、軽量版の画像の取得、元の画像のゴミ箱フォルダへの移動が可能です。軽量版フォルダの外のフォルダは見えません。

プロジェクト全体の静的配信は無効にしています。`.git` や `folders.json` の直接配信は行いません。画面に返すフォルダのパスは、軽量版フォルダからの相対パスだけです。

## 困ったとき

| 状況 | 確認すること |
| --- | --- |
| `python` が見つからない | Python 3のインストールとPATH設定を確認し、PowerShellを開き直してください。 |
| `No module named flask` と表示される | 上記のFlaskインストールを実行し、`.venv` 内のPythonで起動してください。 |
| Raspberry Piの再起動後に画像が0枚になる | `findmnt /mnt/usb` でUSBドライブがマウントされているか、サービスに `RequiresMountsFor=/mnt/usb` を書いたかを確認してください。 |
| Nightdropの接続確認が失敗する | `.env` の `VIEWER_UPLOAD_TOKEN` とアプリのトークンが一致しているか、サーバーを再起動したかを確認し、`data/upload.log` を見てください。 |
| PCでは開けるが別端末では開けない | PCのIPv4アドレス、ファイアウォール、端末間の通信を制限するゲストWi-Fiなどの設定を確認してください。 |
| 画像が表示されない、追加した画像が出ない | `convert.py` を実行したか、`.env` の `VIEWER_SOURCE_DIRS` に元の画像のフォルダがあるか、画面の「📁 フォルダ」の選択を確認し、「再読込」を押してください。 |
| 消したはずの画像が出る | 元の画像を消しても軽量版は残ります。`convert.py --clean` を実行してください。 |
| `convert.py` が「変換できませんでした」と表示する | 画像が壊れていないかを確認してください。Windows では、保存先のパスが260文字を超えると失敗することがあります。`VIEWER_LIGHT_DIR` を `D:\light` のような短いパスにしてください。 |
| 画像がぼける | 元の画像の解像度を確認してください。元の画像が小さいと、画面に拡大して表示されるため、軽量版でなくてもぼけて見えます。画面の長辺が 2752px より大きい端末で見る場合は、`VIEWER_LIGHT_MAX_PX` を画面の長辺まで大きくし、`convert.py --rebuild` を実行してください。 |
| 画像の切り替えが遅い | サーバーを起動した画面の `[画像]` の行で、送った画像のサイズを確認してください。長辺が大きい画像の軽量版が大きい場合は、`VIEWER_LIGHT_QUALITY` か `VIEWER_LIGHT_MAX_PX` を下げ、`convert.py --rebuild` を実行してください。小さい画像は画質を落とさないため、元の画像に近い大きさになります。 |
| `convert.py` で `No module named 'PIL'` と表示される | Pillow を入れてください（`pip install -r requirements.txt`）。 |
