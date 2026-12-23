"""
軽量版の画像の置き場所
  - convert.py が元の画像を縮小・変換し、軽量版フォルダ（VIEWER_LIGHT_DIR）に保存する。元の画像は変えない
  - 元のディレクトリ構成をそのまま写す。どの画像の軽量版かはパスから分かるので、対応表は持たない
      D:\\ai\\2026-10\\0001.png  →  <軽量版フォルダ>\\ai\\2026-10\\0001.png.webp
  - 軽量版の更新日時は元の画像に合わせる。違っていれば、元の画像が差し替えられている
  - 縮小しない画像は、元のファイルをそのまま使うことがある。名前は .webp でも、中身は JPEG などのことがある
server.py も使うので、変換に使う Pillow はここでは読み込まない。
"""

import os

from config import IMAGE_EXTENSIONS, LIBRARY_DIR, LIGHT_DIR, SOURCE_DIRS, image_mimetype, is_within, scan_images

LIGHT_EXT = ".webp"
COPIED_EXTENSIONS = {".gif"}  # 変換するとアニメーションが止まる形式。名前も中身もそのままコピーする
# 軽量版の拡張子と、中身の形式が分からないときの Content-Type
LIGHT_MIMETYPES = {LIGHT_EXT: "image/webp", ".gif": "image/gif"}
SNIFF_BYTES = 32
MTIME_TOLERANCE_SECONDS = 2  # FAT32 は更新日時を2秒単位でしか記録できない


# ============================================================
#  変換元のフォルダ
# ============================================================

def root_name(directory):
    """軽量版フォルダの直下に作るフォルダの名前。. で始まると表示されないので、先頭の . は取る。"""
    drive = os.path.splitdrive(directory)[0].rstrip(":").replace("\\", "/")
    name = (os.path.basename(directory) or drive.rsplit("/", 1)[-1]).lstrip(".")
    if not name:
        raise ValueError(f"変換元のフォルダに名前がないため使えません: {directory}")
    return name


def is_covered(directory, others):
    """others のどれかを変換すれば directory の画像も変換されるか（. で始まるフォルダの中は変換されない）。"""
    for other in others:
        if other != directory and is_within(directory, other):
            rel = os.path.relpath(os.path.realpath(directory), os.path.realpath(other))
            if not any(part.startswith(".") for part in rel.split(os.sep)):
                return True
    return False


def source_roots():
    """変換元のフォルダを {軽量版フォルダの直下の名前: 変換元の絶対パス} で返す。設定が使えなければ ValueError。"""
    unique = {}
    for directory in [*SOURCE_DIRS, LIBRARY_DIR]:
        unique.setdefault(os.path.normcase(os.path.realpath(directory)), directory)
    directories = list(unique.values())

    roots = {}
    for directory in directories:
        if is_within(directory, LIGHT_DIR):
            raise ValueError(f"変換元のフォルダが軽量版フォルダ（{LIGHT_DIR}）の中にあります: {directory}")
        if is_covered(directory, directories):
            continue
        name = root_name(directory)
        same = next((d for n, d in roots.items() if n.casefold() == name.casefold()), None)
        if same:
            raise ValueError(f"変換元のフォルダの名前が重なっています（どちらかの名前を変えてください）: {same} と {directory}")
        roots[name] = directory
    return roots


# ============================================================
#  元の画像と軽量版の対応
# ============================================================

def light_for(name, root, source):
    """変換元のフォルダ root（軽量版フォルダでの名前は name）にある画像 source の、軽量版のパス。"""
    light = os.path.join(LIGHT_DIR, name, os.path.relpath(source, root))
    # 0001.png と 0001.jpg の軽量版が重ならないように、元の拡張子も残す
    return light if os.path.splitext(source)[1].lower() in COPIED_EXTENSIONS else light + LIGHT_EXT


def source_for(light, roots):
    """軽量版 light の元の画像のパス（あるとは限らない）。変換元の設定から外れていれば None。"""
    name, _, rel = os.path.relpath(light, LIGHT_DIR).partition(os.sep)
    if name not in roots or not rel:
        return None
    if os.path.splitext(rel)[1].lower() == LIGHT_EXT:
        rel = rel[:-len(LIGHT_EXT)]
    return os.path.join(roots[name], rel)


def content_type(light):
    """軽量版を送るときの Content-Type。中身が WebP とは限らないので、拡張子ではなく中身で決める。"""
    with open(light, "rb") as f:
        head = f.read(SNIFF_BYTES)
    return image_mimetype(head) or LIGHT_MIMETYPES[os.path.splitext(light)[1].lower()]


def is_current(light, source):
    """軽量版 light が、今の元の画像 source から作ったものか。"""
    try:
        return abs(os.path.getmtime(light) - os.path.getmtime(source)) <= MTIME_TOLERANCE_SECONDS
    except OSError:
        return False


# ============================================================
#  画像の一覧
# ============================================================

def scan_sources(root, folder=None):
    """変換元のフォルダ root の画像。folder（root の中のフォルダ）を渡すと、その中だけを見る。"""
    real_root = os.path.realpath(root)
    exclude = None
    if is_within(LIGHT_DIR, root):  # 軽量版をもう一度変換しないように
        exclude = os.path.join(root, os.path.relpath(os.path.realpath(LIGHT_DIR), real_root))
    if folder:
        # シンボリックリンクを通ったパスで渡されても、root から始まるパスにそろえる
        folder = os.path.normpath(os.path.join(root, os.path.relpath(os.path.realpath(folder), real_root)))
    return scan_images(folder or root, IMAGE_EXTENSIONS, exclude)


def scan_lights(folder):
    """軽量版フォルダの中のフォルダ folder にある軽量版。"""
    return scan_images(folder, LIGHT_MIMETYPES)


# ============================================================
#  軽量版フォルダからの相対パス（画面とのやりとりと folders.json に使う。区切りは / ）
# ============================================================

def resolve_light(rel):
    """相対パスを絶対パスにする。軽量版フォルダの外を指していれば None。"""
    if not isinstance(rel, str):
        return None
    path = os.path.normpath(os.path.join(LIGHT_DIR, rel))
    return path if is_within(path, LIGHT_DIR) else None


def relative_light(path):
    return os.path.relpath(path, LIGHT_DIR).replace(os.sep, "/")
