"""
表示用の軽い画像
  - PNG / BMP を WebP か JPEG に変換して保存し、ビュアーにはこちらを返す。元の画像は変えない
  - 保存するファイル名は、元の画像のパス・更新日時・サイズと変換の設定から決める
    （元の画像を差し替えたり設定を変えたりすると、別のファイルとして作り直す）
  - まとめて変換するのは convert.py。サーバーは、変換済みがない画像を元のまま返したあと、裏で1枚ずつ変換する
  - 変換には Pillow が必要。入っていなければ変換せず、元の画像を返す
"""

import hashlib
import os
import queue
import re
import threading
import uuid

try:
    from PIL import Image, ImageOps, features
except ImportError:  # Pillow が無くてもサーバーは動かす
    Image = None

# 形式ごとの Pillow での名前・拡張子・Content-Type
FORMATS = {
    "webp": ("WEBP", ".webp", "image/webp"),
    "jpeg": ("JPEG", ".jpg", "image/jpeg"),
}
# 画質を落とさずに保存する形式だけ変換する。JPEG などは変換しても小さくなりにくく、GIF はアニメーションが止まる
SOURCE_EXTENSIONS = {".png", ".bmp"}
# 色の情報（ICC プロファイル）を引き継ぐ元の画像の色の形。白黒の画像のプロファイルはカラーにすると合わない
ICC_MODES = {"RGB", "RGBA", "P", "PA"}
BACKGROUND = (0, 0, 0)  # JPEG は透明にできないので、ビュアーの背景と同じ黒に重ねる
OPAQUE = 255

KEY_LENGTH = 32  # ファイル名にするハッシュ値の桁数
TMP_SUFFIX = ".tmp"
_EXTS = "|".join(re.escape(ext) for _, ext, _ in FORMATS.values())
# 保存先にあるファイルのうち、このモジュールが作ったもの（これ以外は消さない）
PREVIEW_NAME = re.compile(rf"[0-9a-f]{{{KEY_LENGTH}}}(?:{_EXTS})")
TMP_NAME = re.compile(rf"[0-9a-f]{{{KEY_LENGTH}}}(?:{_EXTS})\.[0-9a-f]{{32}}{re.escape(TMP_SUFFIX)}")

# lookup が返す、どちらの画像を送るかとその理由（サーバーのログに出す）
SERVED_PREVIEW     = "変換済み"
SERVED_PENDING     = "未変換（裏で変換します）"
SERVED_NOT_SMALLER = "元の画像（変換しても小さくならない）"
SERVED_SKIPPED     = "元の画像（変換しない形式）"
SERVED_DISABLED    = "元の画像（変換が無効。理由はサーバー起動時の表示）"
SERVED_UNREADABLE  = "元の画像（読み取れない）"


class Previews:
    def __init__(self, directory, fmt, quality):
        if fmt and fmt not in FORMATS:
            raise ValueError(f"VIEWER_PREVIEW_FORMAT は {' / '.join(FORMATS)} のどれかか、空にしてください: {fmt}")
        self.directory = directory
        self.fmt = fmt
        self.quality = quality
        self.disabled_reason = self._disabled_reason()
        self.enabled = not self.disabled_reason
        if self.enabled:
            os.makedirs(directory, exist_ok=True)
        self._pending = set()
        self._lock = threading.Lock()
        self._queue = None

    def _disabled_reason(self):
        if not self.fmt:
            return "VIEWER_PREVIEW_FORMAT が空のため、変換しません"
        if Image is None:
            return "Pillow が入っていないため、変換しません（pip install -r requirements.txt）"
        if self.fmt == "webp" and not features.check("webp"):
            return "この Pillow は WebP に対応していないため、変換しません"
        return ""

    def describe(self):
        if not self.enabled:
            return self.disabled_reason
        return f"{self.fmt.upper()}（画質{self.quality}）に変換して {self.directory} に保存"

    # ---------- 保存先 ----------

    def path_for(self, source, st=None):
        """source を変換した画像の保存先。変換しない形式・読めない画像なら None。"""
        if not self.enabled or os.path.splitext(source)[1].lower() not in SOURCE_EXTENSIONS:
            return None
        try:
            st = st or os.stat(source)
        except OSError:
            return None
        # 受信した画像とフォルダを読み込んだ画像でパスの書き方が違っても、同じファイルなら同じ名前にする
        real = os.path.normcase(os.path.realpath(source))
        key = "\0".join((real, str(st.st_mtime_ns), str(st.st_size), self.fmt, str(self.quality)))
        name = hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()[:KEY_LENGTH]
        return os.path.join(self.directory, name + FORMATS[self.fmt][1])

    def stored(self):
        """保存先にある、変換した画像のファイル名。"""
        return [n for n in os.listdir(self.directory) if PREVIEW_NAME.fullmatch(n)]

    def remove(self, dest):
        """変換した画像を消す（元の画像を削除したとき）。"""
        if dest:
            try:
                os.remove(dest)
            except OSError:
                pass

    def remove_leftovers(self, older_than_seconds, now):
        """途中で止まった変換の一時ファイルを消し、消した数を返す。"""
        removed = 0
        for name in os.listdir(self.directory):
            path = os.path.join(self.directory, name)
            try:
                if TMP_NAME.fullmatch(name) and now - os.path.getmtime(path) > older_than_seconds:
                    os.remove(path)
                    removed += 1
            except OSError:
                pass
        return removed

    # ---------- 配信 ----------

    def lookup(self, source):
        """ビュアーに返すファイル、Content-Type（None ならファイル名から決める）、どちらを送るか（SERVED_*）。
        変換済みで元の画像より小さければそちらを返す。変換済みがなければ元の画像を返し、裏で変換を始める。"""
        if not self.enabled:
            return source, None, SERVED_DISABLED
        if os.path.splitext(source)[1].lower() not in SOURCE_EXTENSIONS:
            return source, None, SERVED_SKIPPED
        try:
            st = os.stat(source)
        except OSError:
            return source, None, SERVED_UNREADABLE
        dest = self.path_for(source, st)
        try:
            if os.path.getsize(dest) < st.st_size:
                return dest, FORMATS[self.fmt][2], SERVED_PREVIEW
            return source, None, SERVED_NOT_SMALLER
        except OSError:
            self.convert_later(source)
            return source, None, SERVED_PENDING

    def convert_later(self, source):
        """source の変換を裏の1本のスレッドに頼む（同じ画像を重ねて頼まない）。"""
        with self._lock:
            if source in self._pending:
                return
            self._pending.add(source)
            if self._queue is None:
                self._queue = queue.SimpleQueue()
                threading.Thread(target=self._work, name="preview", daemon=True).start()
        self._queue.put(source)

    def _work(self):
        while True:
            source = self._queue.get()
            try:
                self.convert(source)
            except Exception as e:
                print(f"[警告] 表示用の画像を作れませんでした: {source}: {e!r}")
            finally:
                with self._lock:
                    self._pending.discard(source)

    # ---------- 変換 ----------

    def convert(self, source):
        """source を変換して保存する。保存したら True、変換済み・変換しない形式なら False。"""
        dest = self.path_for(source)
        if dest is None or os.path.exists(dest):
            return False
        # 書き終わるまで別の名前にしておき、書きかけのファイルを返さないようにする
        tmp = f"{dest}.{uuid.uuid4().hex}{TMP_SUFFIX}"
        try:
            self.encode(source, tmp)
            try:
                os.replace(tmp, dest)
            except OSError:
                # サーバーと convert.py が同時に作った場合など（Windows では開かれているファイルを置き換えられない）
                if not os.path.exists(dest):
                    raise
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return True

    def encode(self, source, fp):
        """source を変換して fp（ファイル名か、書き込めるファイルオブジェクト）に書く。"""
        pil_format = FORMATS[self.fmt][0]
        with Image.open(source) as im:
            options = {"quality": self.quality}
            if im.mode in ICC_MODES and im.info.get("icc_profile"):
                options["icc_profile"] = im.info["icc_profile"]
            if pil_format == "JPEG":
                options["optimize"] = True
            # 向きの情報（EXIF）は保存しないので、先に画像そのものを回しておく
            self._flatten(ImageOps.exif_transpose(im)).save(fp, pil_format, **options)

    def _flatten(self, im):
        """保存する形式で扱える色の形にする。透明な部分がなければ透明度の情報は捨てる。"""
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            if rgba.getchannel("A").getextrema()[0] == OPAQUE:
                return rgba.convert("RGB")
            if self.fmt == "webp":
                return rgba
            background = Image.new("RGBA", rgba.size, BACKGROUND + (OPAQUE,))
            return Image.alpha_composite(background, rgba).convert("RGB")
        return im.convert("RGB")
