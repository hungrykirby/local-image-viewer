"""
表示用の軽い画像（preview.py）をまとめて作る。サーバーを動かしたままでも実行できる。
使い方:
  python convert.py              設定済みのフォルダ（folders.json）の PNG / BMP を変換する
  python convert.py --clean      変換したあと、今のフォルダの画像に当たらない変換済みの画像を消す
  python convert.py --workers 2  同時に変換する数を変える（初期値は CPU のコア数）
変換済みの画像は飛ばすので、途中で止めても（Ctrl+C）、何度実行してもよい。
"""

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import config
from preview import Previews

STALE_TMP_SECONDS = 60 * 60  # これより古い一時ファイルは、途中で止まった変換の残り
PROGRESS_EVERY_SECONDS = 10
MB = 1024 ** 2  # Windows のエクスプローラーの表示に合わせる
GB = 1024 ** 3
EXIT_INTERRUPTED = 130

worker_previews = None


def make_previews():
    return Previews(config.PREVIEW_DIR, config.PREVIEW_FORMAT, config.PREVIEW_QUALITY)


def init_worker():
    global worker_previews
    worker_previews = make_previews()


def convert_one(source):
    return worker_previews.convert(source)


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


def run(todo, workers):
    """todo の画像を変換し、失敗した数を返す。"""
    failed = 0
    start = last = time.monotonic()
    pool = ProcessPoolExecutor(max_workers=workers, initializer=init_worker)
    try:
        futures = {pool.submit(convert_one, source): source for source in todo}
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
    except KeyboardInterrupt:
        pool.shutdown(wait=False, cancel_futures=True)
        print("中断しました。もう一度実行すると、続きから変換します")
        sys.exit(EXIT_INTERRUPTED)
    pool.shutdown()
    return failed


def clean(previews, folders, expected):
    """今のフォルダの画像に当たらない変換済みの画像を消す。"""
    missing = [f for f in folders if not os.path.isdir(f)]
    if not folders or missing:
        # USB ドライブが外れているときなどに、全部消してしまわないように
        print("見つからないフォルダがある（またはフォルダが未設定の）ため、変換済みの画像は消しません")
        return
    keep = {os.path.basename(dest) for dest in expected}
    stale = [os.path.join(previews.directory, n) for n in previews.stored() if n not in keep]
    size = total_size(stale)
    for path in stale:
        previews.remove(path)
    print(f"今のフォルダの画像に当たらない変換済みの画像を {len(stale)} 枚（{format_size(size)}）消しました")


def main():
    parser = argparse.ArgumentParser(description="表示用の軽い画像をまとめて作る")
    parser.add_argument("--clean", action="store_true",
                        help="変換したあと、今のフォルダの画像に当たらない変換済みの画像を消す")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1,
                        help="同時に変換する数（初期値: CPU のコア数）")
    args = parser.parse_args()

    previews = make_previews()
    if not previews.enabled:
        print(previews.disabled_reason)
        return 1
    print(f"表示用の画像: {previews.describe()}")
    previews.remove_leftovers(STALE_TMP_SECONDS, time.time())

    folders = config.load_folders()
    images = config.scan_images(folders)
    expected = {}  # 変換した画像の保存先 → 元の画像
    for path in images:
        dest = previews.path_for(path)
        if dest:
            expected.setdefault(dest, path)
    todo = [source for dest, source in expected.items() if not os.path.exists(dest)]
    print(f"変換する画像: {len(todo)} 枚"
          f"（変換済み {len(expected) - len(todo)} 枚、変換しない形式 {len(images) - len(expected)} 枚）")

    failed = run(todo, max(1, args.workers)) if todo else 0
    done = [dest for dest in expected if os.path.exists(dest)]
    print(f"変換済み: {len(done)} 枚  元の画像 {format_size(total_size(expected[d] for d in done))}"
          f" → 変換した画像 {format_size(total_size(done))}")
    if failed:
        print(f"変換できなかった画像: {failed} 枚（上の警告を見てください）")
    if args.clean:
        clean(previews, folders, expected)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
