"""
設定（.env → 環境変数。環境変数が優先）と、表示するフォルダの選択・フォルダ内の画像の検索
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


def resolve_dirs(value):
    """区切り文字（Windows は ; 、それ以外は : ）で並べたフォルダを、それぞれ解決する。"""
    return [resolve_dir(v.strip()) for v in value.split(os.pathsep) if v.strip()]


load_dotenv(os.path.join(APP_DIR, ".env"))

HOST              = os.environ.get("VIEWER_HOST", "0.0.0.0")
PORT              = int(os.environ.get("VIEWER_PORT", "5000"))
UPLOAD_TOKEN      = os.environ.get("VIEWER_UPLOAD_TOKEN", "")
# Windows は C:\Users\<名前>\Pictures\Nightdrop、Raspberry Pi は /home/<ユーザー>/Pictures/Nightdrop
LIBRARY_DIR       = resolve_dir(os.environ.get("VIEWER_LIBRARY_DIR", os.path.join("~", "Pictures", "Nightdrop")))
DATA_DIR          = resolve_dir(os.environ.get("VIEWER_DATA_DIR", "data"))
MAX_UPLOAD_BYTES  = int(os.environ.get("VIEWER_MAX_UPLOAD_MB", "50")) * 1024 * 1024

# 軽量版（light.py）。convert.py が SOURCE_DIRS と受信フォルダの画像を変換して LIGHT_DIR に保存し、
# ビュアーは LIGHT_DIR にある画像だけを表示する
SOURCE_DIRS       = resolve_dirs(os.environ.get("VIEWER_SOURCE_DIRS", ""))
LIGHT_DIR         = resolve_dir(os.environ.get("VIEWER_LIGHT_DIR") or os.path.join(DATA_DIR, "light"))
LIGHT_MAX_PX      = int(os.environ.get("VIEWER_LIGHT_MAX_PX") or 2752)  # 13インチの iPad Pro の画面の長辺
LIGHT_QUALITY     = int(os.environ.get("VIEWER_LIGHT_QUALITY") or 85)

FOLDERS_JSON = os.path.join(APP_DIR, "folders.json")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}
AVIF_BRANDS = {b"avif", b"avis", b"mif1", b"msf1"}


def image_mimetype(head):
    """ファイルの先頭のバイト列から、画像の Content-Type を判定する。画像でなければ None。"""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"BM"):
        return "image/bmp"
    if head[4:8] == b"ftyp" and head[8:12] in AVIF_BRANDS:
        return "image/avif"
    return None


# ============================================================
#  表示するフォルダの選択（LIGHT_DIR からの相対パス。区切りは / ）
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
#  フォルダ内の画像の検索
# ============================================================

def is_within(path, directory):
    """path が directory そのものか、その中にあるか（シンボリックリンクをたどった先で比べる）。"""
    try:
        path = os.path.normcase(os.path.realpath(path))
        directory = os.path.normcase(os.path.realpath(directory))
        return os.path.commonpath([path, directory]) == directory
    except ValueError:  # Windows でドライブが違う、パスに使えない文字がある
        return False


def scan_images(folder, extensions, exclude=None):
    """folder 以下にある、拡張子が extensions の画像のパス。exclude のフォルダの中は見ない。"""
    images = []
    for root, dirs, files in os.walk(folder):
        # .trash（削除済み）や .incoming（受信途中）、macOS が作る ._〜 のファイルは画像として扱わない
        dirs[:] = [d for d in dirs if not d.startswith(".") and os.path.join(root, d) != exclude]
        for file in files:
            if not file.startswith(".") and os.path.splitext(file)[1].lower() in extensions:
                images.append(os.path.join(root, file))
    return images
