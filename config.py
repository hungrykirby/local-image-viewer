"""
設定（.env → 環境変数。環境変数が優先）と、表示するフォルダ・画像の一覧
server.py と convert.py が使う。
"""

import json
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def resolve_dir(value):
    """~ をホームフォルダに展開し、相対パスは server.py のあるフォルダ基準で解決する。"""
    return os.path.abspath(os.path.join(APP_DIR, os.path.expanduser(value)))


load_dotenv(os.path.join(APP_DIR, ".env"))

HOST              = os.environ.get("VIEWER_HOST", "0.0.0.0")
PORT              = int(os.environ.get("VIEWER_PORT", "5000"))
UPLOAD_TOKEN      = os.environ.get("VIEWER_UPLOAD_TOKEN", "")
# Windows は C:\Users\<名前>\Pictures\Nightdrop、Raspberry Pi は /home/<ユーザー>/Pictures/Nightdrop
LIBRARY_DIR       = resolve_dir(os.environ.get("VIEWER_LIBRARY_DIR", os.path.join("~", "Pictures", "Nightdrop")))
DATA_DIR          = resolve_dir(os.environ.get("VIEWER_DATA_DIR", "data"))
MAX_UPLOAD_BYTES  = int(os.environ.get("VIEWER_MAX_UPLOAD_MB", "50")) * 1024 * 1024

# 表示用に変換した軽い画像（preview.py）。形式を空にすると変換しない
PREVIEW_FORMAT    = os.environ.get("VIEWER_PREVIEW_FORMAT", "webp").strip().lower()
PREVIEW_QUALITY   = int(os.environ.get("VIEWER_PREVIEW_QUALITY", "85"))
PREVIEW_DIR       = resolve_dir(os.environ.get("VIEWER_PREVIEW_DIR") or os.path.join(DATA_DIR, "preview"))

FOLDERS_JSON = os.path.join(APP_DIR, "folders.json")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}


# ============================================================
#  フォルダ設定
# ============================================================

def load_folders():
    if os.path.isfile(FOLDERS_JSON):
        try:
            with open(FOLDERS_JSON, encoding="utf-8") as f:
                return json.load(f).get("folders", [])
        except Exception:
            pass
    return []


def save_folders(folders):
    with open(FOLDERS_JSON, "w", encoding="utf-8") as f:
        json.dump({"folders": folders}, f, ensure_ascii=False, indent=2)


# ============================================================
#  画像スキャン
# ============================================================

def scan_images(folders):
    images = []
    for folder in folders:
        if not os.path.isdir(folder):
            print(f"[警告] フォルダが見つかりません: {folder}")
            continue
        for root, dirs, files in os.walk(folder):
            # .trash（削除済み）や .incoming（受信途中）は表示しない
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for file in files:
                if os.path.splitext(file)[1].lower() in IMAGE_EXTENSIONS:
                    images.append(os.path.join(root, file))
    print(f"[INFO] 画像ファイル数: {len(images)}")
    return images
