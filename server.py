"""
iPad/Android画像ビュアー サーバー v4
使い方:
  1. pip install -r requirements.txt
  2. .env.example を .env にコピーし、VIEWER_UPLOAD_TOKEN を設定（Nightdropから受信する場合）
  3. .env の VIEWER_SOURCE_DIRS に画像のフォルダを書き、python convert.py で軽量版を作る（軽量版がある画像だけを表示する）
  4. python server.py
  5. ブラウザで http://<PCのIPアドレス>:5000/images を開く（/ は「ページが読み込めませんでした」と出すだけ）
"""

import hmac
import os
import sys
import threading
import time

from flask import Flask, abort, jsonify, request, send_file
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from config import (
    DATA_DIR, HOST, IMAGE_EXTENSIONS, LIBRARY_DIR, LIGHT_DIR, MAX_UPLOAD_BYTES, PORT, UPLOAD_TOKEN,
    load_folders, save_folders,
)
from light import (
    LIGHT_MIMETYPES, is_current, relative_light, resolve_light, scan_lights, source_for, source_roots,
)
from receiver import STATUS_HTTP, Receiver, UploadError

FORM_OVERHEAD_BYTES = 64 * 1024  # バッチ名・ハッシュ値などファイル以外の送信内容の分
VIEWER_PATH = "/images"  # ビュアーの画面のURL
MB = 1024 * 1024

# プロジェクト全体を公開せず、必要なファイルだけを明示的に配信する。
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + FORM_OVERHEAD_BYTES

receiver = Receiver(LIBRARY_DIR, DATA_DIR, MAX_UPLOAD_BYTES, IMAGE_EXTENSIONS)
try:
    SOURCE_ROOTS = source_roots()  # 削除するときに、軽量版から元の画像を探すのに使う
except ValueError as e:
    sys.exit(str(e))

# 表示する軽量版の一覧。画像はインデックスで指定する。削除した画像は None にしてインデックスをずらさない。
IMAGE_LIST = []
IMAGE_LOCK = threading.Lock()


# ============================================================
#  画像スキャン（軽量版フォルダの中だけを見る。元の画像は見ない）
# ============================================================

def selected_folders():
    """表示するフォルダ（軽量版フォルダからの相対パス）。何も選んでいなければ空。"""
    # 軽量版フォルダの外を指す設定（以前の版が保存した、元の画像のフォルダの絶対パス）は使わない
    return [f for f in load_folders() if resolve_light(f)]


def scan(folders):
    images = []
    for path in [resolve_light(f) for f in folders] or [LIGHT_DIR]:
        if not os.path.isdir(path):
            print(f"[警告] フォルダが見つかりません: {path}")
        images.extend(scan_lights(path))
    images = list(dict.fromkeys(images))  # 親と子のフォルダを両方選んだときの重複を除く
    print(f"[INFO] 画像ファイル数: {len(images)}")
    return images


def rescan(folders):
    global IMAGE_LIST
    images = scan(folders)
    with IMAGE_LOCK:
        IMAGE_LIST = images
    return image_summary()


def image_summary():
    with IMAGE_LOCK:
        return {
            "count": len(IMAGE_LIST),
            "indices": [i for i, p in enumerate(IMAGE_LIST) if p is not None],
        }


def image_path(index):
    """番号の画像（軽量版）のパス。なければ 404 を返す。"""
    with IMAGE_LOCK:
        path = IMAGE_LIST[index] if 0 <= index < len(IMAGE_LIST) else None
    if path is None or not os.path.isfile(path):
        abort(404)
    return path


IMAGE_LIST = scan(selected_folders())


# ============================================================
#  ルーティング（ビュアー）
# ============================================================

# ルート（/）は「ページが読み込めませんでした」とだけ表示する。ビュアーは VIEWER_PATH で開く。
NOT_LOADED_PAGE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ページが読み込めませんでした</title>
</head>
<body>
<p>ページが読み込めませんでした</p>
</body>
</html>
"""


@app.route("/")
def root():
    return NOT_LOADED_PAGE


@app.route(VIEWER_PATH)
def index():
    return send_file(os.path.join(app.root_path, "index.html"))


@app.route("/api/images")
def api_images():
    return jsonify(image_summary())


@app.route("/api/image/<int:index>")
def api_image(index):
    path = image_path(index)
    response = send_file(path, mimetype=LIGHT_MIMETYPES[os.path.splitext(path)[1].lower()])
    log_image(index, path, response.status_code)
    return response


def log_image(index, path, status_code):
    """送った画像とそのサイズを、1枚ごとにコンソールに出す。"""
    note = " 304（ブラウザが手元に持っている画像を使う）" if status_code == 304 else ""
    print(f"[画像] {time.strftime('%H:%M:%S')} #{index} {os.path.getsize(path) / MB:.1f}MB{note}"
          f"  {request.remote_addr}  {relative_light(path)}", flush=True)


@app.route("/api/image/<int:index>/delete", methods=["POST"])
def api_delete_image(index):
    """元の画像をゴミ箱フォルダへ移し、軽量版を消す。元の画像を移せないときは、軽量版も消さない。"""
    path = image_path(index)
    source = source_for(path, SOURCE_ROOTS)
    if source is None or not os.path.isfile(source):
        return jsonify({"status": "error", "message": "元の画像が見つからないため削除できません"}), 409
    if not is_current(path, source):
        # 表示中の画像とは違う画像を消してしまわないように
        return jsonify({"status": "error", "message": "元の画像が差し替えられています。convert.py を実行してください"}), 409
    dest, sha256 = receiver.trash(source)
    try:
        os.remove(path)
    except OSError as e:
        print(f"[警告] 軽量版を消せませんでした（convert.py --clean で消せます）: {path}: {e!r}")
    with IMAGE_LOCK:
        if index < len(IMAGE_LIST) and IMAGE_LIST[index] == path:
            IMAGE_LIST[index] = None
    receiver.log("trashed", filename=source, sha256=sha256, remote=request.remote_addr, detail=dest)
    return jsonify({"status": "deleted"})


@app.route("/api/rescan", methods=["POST"])
def api_rescan():
    return jsonify(rescan(selected_folders()))


@app.route("/api/folders", methods=["GET"])
def api_get_folders():
    return jsonify({"folders": selected_folders()})


@app.route("/api/folders", methods=["POST"])
def api_set_folders():
    folders = request.get_json().get("folders", [])
    valid = [f for f in folders if (path := resolve_light(f)) and os.path.isdir(path)]
    save_folders(valid)
    return jsonify({"folders": valid, **rescan(valid)})


def subfolders(path):
    return sorted(e.name for e in os.scandir(path) if e.is_dir() and not e.name.startswith("."))


@app.route("/api/browse")
def api_browse():
    """軽量版フォルダの中のフォルダ。path は軽量版フォルダからの相対パス（空なら直下）。"""
    path = resolve_light(request.args.get("path", ""))
    if path is None or not os.path.isdir(path):
        return jsonify({"error": "not a directory"}), 400
    entries = []
    for name in subfolders(path):
        full = os.path.join(path, name)
        entries.append({"name": name, "path": relative_light(full), "hasChildren": bool(subfolders(full))})
    return jsonify({"entries": entries})


# ============================================================
#  ルーティング（Nightdropからの受信）
# ============================================================

def upload_response(status, message="", **fields):
    return jsonify({"status": status, "message": message, **fields}), STATUS_HTTP[status]


def check_token():
    """共有トークンを確認し、拒否する場合はレスポンスを返す。"""
    if not UPLOAD_TOKEN:
        return jsonify({"status": "error", "message": "VIEWER_UPLOAD_TOKEN が未設定のため受信できません"}), 503
    header = request.headers.get("Authorization", "")
    token = header[len("Bearer "):] if header.startswith("Bearer ") else ""
    if not hmac.compare_digest(token.encode("utf-8"), UPLOAD_TOKEN.encode("utf-8")):
        receiver.log("unauthorized", remote=request.remote_addr, detail=request.path)
        return upload_response("unauthorized", "トークンが違います")
    return None


@app.route("/api/health")
def api_health():
    denied = check_token()
    if denied:
        return denied
    return jsonify({"status": "ok"})


@app.route("/api/upload", methods=["POST"])
def api_upload():
    denied = check_token()
    if denied:
        return denied

    remote = request.remote_addr
    try:
        form = request.form
        file = request.files.get("file")
    except BadRequest as e:
        # 通信が途中で切れた場合など
        receiver.log("corrupted", remote=remote, detail=e.description)
        return upload_response("corrupted", "送信内容を読み取れませんでした")

    batch    = form.get("batch", "")
    sha256   = form.get("sha256", "")
    filename = form.get("filename") or (file.filename if file else "")
    log_info = {"batch": batch, "filename": filename, "sha256": sha256, "remote": remote}

    if file is None:
        receiver.log("invalid", **log_info, detail="file がありません")
        return upload_response("invalid", "file がありません")

    try:
        # 受信した画像は、次に convert.py を実行したときに表示対象になる
        status, dest = receiver.receive(file.stream, batch, sha256, filename, form.get("modified_at"))
    except UploadError as e:
        receiver.log(e.status, **log_info, detail=e.message)
        return upload_response(e.status, e.message)
    except Exception as e:
        receiver.log("error", **log_info, detail=repr(e))
        return upload_response("error", "サーバーで保存に失敗しました")

    rel = os.path.relpath(dest, LIBRARY_DIR) if dest else None
    receiver.log(status, **log_info, detail=rel or "")
    return upload_response(status, path=rel)


@app.errorhandler(RequestEntityTooLarge)
def handle_too_large(e):
    receiver.log("too_large", remote=request.remote_addr, detail=request.content_length)
    return upload_response("too_large", "ファイルサイズが上限を超えています")


# ============================================================

@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


if __name__ == "__main__":
    print("=" * 45)
    print("画像ビュアー サーバー v4 起動中...")
    print(f"画像枚数: {len(IMAGE_LIST)}")
    print(f"受信フォルダ: {LIBRARY_DIR}")
    print(f"軽量版フォルダ: {LIGHT_DIR}")
    if not IMAGE_LIST:
        print("※表示できる画像がありません。convert.py を実行して軽量版を作ってください")
    if not UPLOAD_TOKEN:
        print("※VIEWER_UPLOAD_TOKEN が未設定のため、Nightdropからの受信は無効です")
    print("ブラウザで以下のURLを開いてください:")
    print(f"  http://<このPCのIPアドレス>:{PORT}{VIEWER_PATH}")
    print("  ※IPは「ipconfig」コマンドで確認")
    print("=" * 45)
    try:
        from waitress import serve
    except ImportError:
        app.run(host=HOST, port=PORT, debug=False)
    else:
        # waitress 側の受信上限（初期値1GB）は Flask の上限より大きいままにする。
        # 同じ値にすると、上限超過時に waitress が送信途中で接続を切り、
        # アプリは too_large を受け取れず通信エラーとしてバッチを中断してしまう。
        serve(app, host=HOST, port=PORT)
