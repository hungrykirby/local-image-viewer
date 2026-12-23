"""
元の画像から、ビュアーに表示する軽量版を作る。ビュアーに出るのは軽量版がある画像だけ。
使い方:
  python convert.py                  変換元のフォルダ（VIEWER_SOURCE_DIRS と受信フォルダ）の画像を変換する
  python convert.py D:\\ai\\2026-10    変換元のうち、このフォルダの中だけを変換する
  python convert.py --estimate       変換せずに、保存先の空き容量と、変換に必要な容量の見込みだけを表示する
  python convert.py --rebuild        変換済みの画像も作り直す（長辺・画質の設定を変えたとき）
  python convert.py --clean          変換したあと、元の画像がなくなった軽量版を消す
  python convert.py --workers 2      同時に変換する数を変える（初期値は CPU のコア数）
変換を始める前に、保存先の空き容量と必要な容量の見込みを表示する。足りない見込みなら始めない（--force で続ける）。
変換済みの画像は飛ばすので、途中で止めても（Ctrl+C）、何度実行してもよい。サーバーを動かしたままでも実行できる。
"""

import argparse
import io
import os
import random
import shutil
import sys
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed

from PIL import Image, ImageOps

import config
import light

# もともと非可逆に圧縮されている形式（Pillow での名前）。縮小しないなら、圧縮し直さずにそのまま使う
LOSSY_FORMATS = {"JPEG", "MPO", "WEBP", "AVIF"}
# 変換するとアニメーションが止まる形式（GIF は拡張子で見分けて、変換しない）
ANIMATED_FORMATS = {"WEBP", "AVIF"}
# 色の情報（ICC プロファイル）を引き継ぐ元の画像の色の形。白黒の画像のプロファイルはカラーにすると合わない
ICC_MODES = {"RGB", "RGBA", "P", "PA"}
OPAQUE = 255
GRAY16_TO_8 = 255 / 65535

MARKER = ".local-image-viewer"  # 軽量版フォルダの目印。これがないフォルダには、書き込みも削除もしない
MARKER_TEXT = "local-image-viewer の convert.py が作る軽量版のフォルダです。\n"
TMP_DIR = ".tmp"  # 書きかけの軽量版の置き場所（軽量版フォルダの中に置き、移動を一瞬で済ませる）
TMP_SUFFIX = ".tmp"
STALE_TMP_SECONDS = 60 * 60  # これより古い一時ファイルは、途中で止まった変換の残り

PROGRESS_EVERY_SECONDS = 10
ESTIMATE_SAMPLE = 20  # 必要な容量を見積もるのに使う枚数（変換済みが足りなければ、この枚数を試しに変換する）
MB = 1024 ** 2  # Windows のエクスプローラーの表示に合わせる
GB = 1024 ** 3
EXIT_INTERRUPTED = 130


# ============================================================
#  1枚の変換（別のプロセスで動く）
# ============================================================

def encode(source):
    """source の軽量版の中身を返す。
    長辺が LIGHT_MAX_PX を超える画像は、縮小して非可逆の WebP にする。
    縮小しない画像は画質を落とさない。画面に拡大して表示されるので、非可逆に圧縮すると細部と色がにじんで見える。"""
    with open(source, "rb") as f:
        original = f.read()
    if os.path.splitext(source)[1].lower() in light.COPIED_EXTENSIONS:
        return original
    with Image.open(io.BytesIO(original)) as im:
        shrink = max(im.size) > config.LIGHT_MAX_PX
        animated = im.format in ANIMATED_FORMATS and getattr(im, "is_animated", False)
        if animated or (im.format in LOSSY_FORMATS and not shrink):
            return original
        options = {}
        if im.mode in ICC_MODES and im.info.get("icc_profile"):
            options["icc_profile"] = im.info["icc_profile"]
        # 向きの情報（EXIF）は保存しないので、先に画像そのものを回しておく
        converted = flatten(ImageOps.exif_transpose(im))
        if shrink:
            converted.thumbnail((config.LIGHT_MAX_PX, config.LIGHT_MAX_PX), Image.Resampling.LANCZOS)
            options["quality"] = config.LIGHT_QUALITY
        else:
            options["lossless"] = True
        buf = io.BytesIO()
        converted.save(buf, "WEBP", **options)
    # 可逆の WebP にしても元の画像より小さくならなければ、元の画像をそのまま使う
    if not shrink and buf.tell() >= len(original):
        return original
    return buf.getvalue()


def flatten(im):
    """WebP で扱える色の形にする。透明な部分がなければ透明度の情報は捨てる。"""
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        return rgba.convert("RGB") if rgba.getchannel("A").getextrema()[0] == OPAQUE else rgba
    if im.mode.startswith("I"):  # 16bit の白黒（PNG）。そのまま変換すると、ほとんどの部分が真っ白になる
        im = im.point(lambda v: v * GRAY16_TO_8).convert("L")
    return im.convert("RGB")


def convert_one(source, dest):
    st = os.stat(source)  # 変換中に元の画像が変わったら次の実行で作り直すよう、読む前の更新日時を使う
    data = encode(source)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    # 書き終わるまで別の場所に置き、書きかけのファイルがビュアーに出ないようにする
    tmp = os.path.join(config.LIGHT_DIR, TMP_DIR, uuid.uuid4().hex + TMP_SUFFIX)
    try:
        with open(tmp, "xb") as f:
            f.write(data)
        os.utime(tmp, ns=(st.st_mtime_ns, st.st_mtime_ns))
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def encoded_size(source):
    """source を変換したときのサイズ（保存はしない）。変換できなければ None。"""
    try:
        return len(encode(source))
    except Exception:
        return None


# ============================================================
#  軽量版フォルダ
# ============================================================

def prepare_light_dir():
    """軽量版フォルダを用意する。ほかのファイルが入ったフォルダなら、書き込みや --clean で壊さないよう ValueError。"""
    os.makedirs(config.LIGHT_DIR, exist_ok=True)
    marker = os.path.join(config.LIGHT_DIR, MARKER)
    if not os.path.exists(marker):
        if any(not name.startswith(".") for name in os.listdir(config.LIGHT_DIR)):
            raise ValueError("軽量版フォルダに、convert.py が作ったものではないファイルがあります。"
                             f"VIEWER_LIGHT_DIR には空のフォルダか、まだないフォルダを指定してください: {config.LIGHT_DIR}")
        with open(marker, "w", encoding="utf-8") as f:
            f.write(MARKER_TEXT)
    os.makedirs(os.path.join(config.LIGHT_DIR, TMP_DIR), exist_ok=True)


def remove_file(path):
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def remove_leftovers():
    """途中で止まった変換の一時ファイルを消す。"""
    tmp_dir = os.path.join(config.LIGHT_DIR, TMP_DIR)
    for name in os.listdir(tmp_dir):
        path = os.path.join(tmp_dir, name)
        try:
            # 更新日時（mtime）は元の画像に合わせた古い日時なので使えない
            stale = time.time() - os.stat(path).st_ctime > STALE_TMP_SECONDS
        except OSError:
            continue
        if stale and name.endswith(TMP_SUFFIX):
            remove_file(path)


def light_folders():
    """軽量版フォルダの直下にあるフォルダの名前。"""
    return sorted(e.name for e in os.scandir(config.LIGHT_DIR) if e.is_dir() and not e.name.startswith("."))


def clean(roots, missing, expected):
    """元の画像がなくなった軽量版を消す。今の変換元にないフォルダは、別の PC で作ったものかもしれないので触らない。"""
    if missing:
        # USB ドライブが外れているときなどに、全部消してしまわないように
        print("見つからない変換元のフォルダがあるため、軽量版は消しません")
        return
    keep = {os.path.normcase(path) for path in expected}
    removed = size = 0
    for name in light_folders():
        if name not in roots:
            continue
        folder = os.path.join(config.LIGHT_DIR, name)
        lights = light.scan_lights(folder)
        stale = [path for path in lights if os.path.normcase(path) not in keep]
        if stale and len(stale) == len(lights):
            # マウント先のフォルダだけがあって、中身のドライブが外れている場合など
            print(f"[警告] {roots[name]} に、軽量版の元の画像が1枚もないため、軽量版は消しません。"
                  f"本当に全部消す場合は {folder} を削除してください")
            continue
        for path in stale:
            file_size = total_size([path])
            if remove_file(path):
                removed += 1
                size += file_size
        for current, _, _ in os.walk(folder, topdown=False):
            try:
                os.rmdir(current)  # 空のフォルダだけが消える
            except OSError:
                pass
    print(f"元の画像がなくなった軽量版を {removed} 枚（{format_size(size)}）消しました")


# ============================================================
#  表示・容量の見積もり
# ============================================================

def format_duration(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}時間{seconds % 3600 // 60:02d}分"
    if seconds >= 60:
        return f"{seconds // 60}分{seconds % 60:02d}秒"
    return f"{seconds}秒"


def format_size(size):
    return f"{size / GB:.1f}GB" if size >= GB else f"{size / MB:.0f}MB"


def total_size(paths):
    size = 0
    for path in paths:
        try:
            size += os.path.getsize(path)
        except OSError:
            pass
    return size


def estimate_ratio(pool, done, todo):
    """軽量版のサイズ ÷ 元のサイズの見込みと、その根拠。見積もれなければ (None, 理由)。"""
    if len(done) >= ESTIMATE_SAMPLE:
        source_size = total_size(done.values())
        if source_size:
            return total_size(done) / source_size, f"変換済みの {len(done)} 枚から"
    sample = random.sample(list(todo.values()), min(ESTIMATE_SAMPLE, len(todo)))
    pairs = [(source, size) for source, size in zip(sample, pool.map(encoded_size, sample)) if size is not None]
    source_size = total_size(source for source, _ in pairs)
    if not source_size:
        return None, "試しに変換できた画像がない"
    return sum(size for _, size in pairs) / source_size, f"{len(pairs)} 枚を試しに変換した結果から"


# ============================================================
#  まとめて変換
# ============================================================

def run(pool, todo):
    """todo（軽量版のパス → 元の画像）を変換し、失敗した数を返す。"""
    failed = 0
    start = last = time.monotonic()
    futures = {pool.submit(convert_one, source, dest): source for dest, source in todo.items()}
    for done, future in enumerate(as_completed(futures), 1):
        try:
            future.result()
        except Exception as e:
            failed += 1
            print(f"[警告] 変換できませんでした: {futures[future]}: {e!r}")
        now = time.monotonic()
        if now - last >= PROGRESS_EVERY_SECONDS or done == len(todo):
            last = now
            elapsed = now - start
            remaining = elapsed / done * (len(todo) - done)
            print(f"{done}/{len(todo)} 枚（{done / len(todo):.0%}）"
                  f"  経過 {format_duration(elapsed)}  残り約 {format_duration(remaining)}")
    return failed


def convert_all(args, pool, done, todo):
    """容量を見積もってから todo を変換する。終了コードを返す。"""
    free = shutil.disk_usage(config.LIGHT_DIR).free
    print(f"保存先の空き容量: {format_size(free)}")
    ratio, basis = estimate_ratio(pool, done, todo)
    if ratio is None:
        print(f"必要な容量を見積もれませんでした（{basis}）")
        if args.estimate:
            return 1
    else:
        # 作り直す画像は、今ある軽量版と置き換わる
        need = max(0, total_size(todo.values()) * ratio - total_size(todo))
        print(f"必要な容量の見込み: 約 {format_size(need)}（{basis}。実際は前後します）")
        if args.estimate:
            return 0
        if need > free and not args.force:
            print("空き容量が足りない見込みのため、変換を始めません。"
                  "保存先（VIEWER_LIGHT_DIR）を空きの多いドライブにするか、長辺（VIEWER_LIGHT_MAX_PX）か"
                  "画質（VIEWER_LIGHT_QUALITY）を下げてください。それでも変換する場合は --force を付けて実行してください")
            return 1
    failed = run(pool, todo)
    if failed:
        print(f"変換できなかった画像: {failed} 枚（上の警告を見てください）")
    return 1 if failed else 0


def select_roots(roots, folder):
    """folder が入っている変換元だけにする。"""
    if not os.path.isdir(folder):
        raise ValueError(f"フォルダが見つかりません: {folder}")
    if config.is_within(folder, config.LIGHT_DIR):
        raise ValueError(f"軽量版フォルダの中は変換できません: {folder}")
    selected = {name: root for name, root in roots.items() if config.is_within(folder, root)}
    if not selected:
        raise ValueError(f"変換元のフォルダ（VIEWER_SOURCE_DIRS と受信フォルダ）の中にありません: {folder}")
    return selected


def main():
    parser = argparse.ArgumentParser(description="ビュアーに表示する軽量版の画像を作る")
    parser.add_argument("folder", nargs="?",
                        help="変換元のうち、このフォルダの中だけを変換する（省略すると全部）")
    parser.add_argument("--estimate", action="store_true",
                        help="変換せずに、保存先の空き容量と、変換に必要な容量の見込みだけを表示する")
    parser.add_argument("--force", action="store_true",
                        help="空き容量が足りない見込みでも変換する")
    parser.add_argument("--rebuild", action="store_true",
                        help="変換済みの画像も作り直す（長辺・画質の設定を変えたとき）")
    parser.add_argument("--clean", action="store_true",
                        help="変換したあと、元の画像がなくなった軽量版を消す")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1,
                        help="同時に変換する数（初期値: CPU のコア数）")
    args = parser.parse_args()
    if args.clean and args.folder:
        parser.error("--clean はフォルダの指定と一緒には使えません")

    folder = os.path.abspath(os.path.expanduser(args.folder)) if args.folder else None
    try:
        all_roots = light.source_roots()
        roots = select_roots(all_roots, folder) if folder else all_roots
        prepare_light_dir()
    except ValueError as e:
        print(e)
        return 1
    remove_leftovers()
    print(f"軽量版フォルダ: {config.LIGHT_DIR}（長辺 {config.LIGHT_MAX_PX}px まで、画質 {config.LIGHT_QUALITY}）")

    expected = {}  # 軽量版のパス → 元の画像
    missing = []
    for name, root in roots.items():
        if not os.path.isdir(root):
            if root == config.LIBRARY_DIR and not os.path.isdir(os.path.join(config.LIGHT_DIR, name)):
                continue  # Nightdrop からの受信をまだ使っていない
            print(f"[警告] 変換元のフォルダが見つかりません: {root}")
            missing.append(root)
            continue
        sources = light.scan_sources(root, folder)
        print(f"変換元: {folder or root}  {len(sources)} 枚")
        expected.update((light.light_for(name, root, source), source) for source in sources)
    extra = [name for name in light_folders() if name not in all_roots]
    if extra:
        print(f"今の変換元にないフォルダが軽量版にあります（--clean でも消しません。不要なら手で削除してください）: {'、'.join(extra)}")

    done = {} if args.rebuild else {d: s for d, s in expected.items() if light.is_current(d, s)}
    todo = {d: s for d, s in expected.items() if d not in done}
    print(f"変換する画像: {len(todo)} 枚（{format_size(total_size(todo.values()))}）  変換済み: {len(done)} 枚")

    status = 0
    if todo:
        pool = ProcessPoolExecutor(max_workers=max(1, args.workers))
        try:
            status = convert_all(args, pool, done, todo)
        except KeyboardInterrupt:
            print("中断しています（変換中の画像が終わるのを待ちます）")
            # 待たずに抜けると、残りの画像を取り消す前に pool が破棄され、最後まで変換してしまう
            pool.shutdown(cancel_futures=True)
            print("中断しました。もう一度実行すると、続きから変換します")
            return EXIT_INTERRUPTED
        pool.shutdown()
    if args.estimate:
        return status

    done = {d: s for d, s in expected.items() if light.is_current(d, s)}
    print(f"変換済み: {len(done)} 枚  元の画像 {format_size(total_size(done.values()))}"
          f" → 軽量版 {format_size(total_size(done))}")
    if args.clean:
        clean(roots, missing, expected)
    return status


if __name__ == "__main__":
    sys.exit(main())
