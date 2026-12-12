"""
表示用の軽い画像（preview.py）をまとめて作る。サーバーを動かしたままでも実行できる。
使い方:
  python convert.py              設定済みのフォルダ（folders.json）の PNG / BMP を変換する
  python convert.py --estimate   変換せずに、保存先の空き容量と、変換に必要な容量の見込みだけを表示する
  python convert.py --clean      変換したあと、今のフォルダの画像に当たらない変換済みの画像を消す
  python convert.py --workers 2  同時に変換する数を変える（初期値は CPU のコア数）
変換を始める前に、保存先の空き容量と必要な容量の見込みを表示する。足りない見込みなら始めない（--force で続ける）。
変換済みの画像は飛ばすので、途中で止めても（Ctrl+C）、何度実行してもよい。
"""

import argparse
import io
import os
import random
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import config
from preview import Previews

STALE_TMP_SECONDS = 60 * 60  # これより古い一時ファイルは、途中で止まった変換の残り
PROGRESS_EVERY_SECONDS = 10
ESTIMATE_SAMPLE = 20  # 必要な容量を見積もるのに使う枚数（変換済みが足りなければ、この枚数を試しに変換する）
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


def encoded_size(source):
    """source を変換したときのサイズ（保存はしない）。変換できなければ None。"""
    buf = io.BytesIO()
    try:
        worker_previews.encode(source, buf)
    except Exception:
        return None
    return buf.tell()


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


def estimate_ratio(pool, expected, todo):
    """変換後のサイズ ÷ 元のサイズの見込みと、その根拠。見積もれなければ (None, 理由)。"""
    done = [(dest, source) for dest, source in expected.items() if os.path.exists(dest)]
    if len(done) >= ESTIMATE_SAMPLE:
        source_size = total_size(source for _, source in done)
        if source_size:
            return total_size(dest for dest, _ in done) / source_size, f"変換済みの {len(done)} 枚から"
    sample = random.sample(todo, min(ESTIMATE_SAMPLE, len(todo)))
    pairs = [(source, size) for source, size in zip(sample, pool.map(encoded_size, sample)) if size is not None]
    source_size = total_size(source for source, _ in pairs)
    if not source_size:
        return None, "試しに変換できた画像がない"
    return sum(size for _, size in pairs) / source_size, f"{len(pairs)} 枚を試しに変換した結果から"


def run(pool, todo):
    """todo の画像を変換し、失敗した数を返す。"""
    failed = 0
    start = last = time.monotonic()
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


def convert_all(args, pool, expected, todo, free):
    """容量を見積もってから todo を変換する。終了コードを返す。"""
    ratio, basis = estimate_ratio(pool, expected, todo)
    if ratio is None:
        print(f"必要な容量を見積もれませんでした（{basis}）")
        if args.estimate:
            return 1
    else:
        need = total_size(todo) * ratio
        print(f"必要な容量の見込み: 約 {format_size(need)}（{basis}。実際は前後します）")
        if args.estimate:
            return 0
        if need > free and not args.force:
            print("空き容量が足りない見込みのため、変換を始めません。"
                  "保存先（VIEWER_PREVIEW_DIR）を空きの多いドライブにするか、画質（VIEWER_PREVIEW_QUALITY）を下げてください。"
                  "それでも変換する場合は --force を付けて実行してください")
            return 1
    failed = run(pool, todo)
    if failed:
        print(f"変換できなかった画像: {failed} 枚（上の警告を見てください）")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description="表示用の軽い画像をまとめて作る")
    parser.add_argument("--estimate", action="store_true",
                        help="変換せずに、保存先の空き容量と、変換に必要な容量の見込みだけを表示する")
    parser.add_argument("--force", action="store_true",
                        help="空き容量が足りない見込みでも変換する")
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
    free = shutil.disk_usage(previews.directory).free
    print(f"保存先の空き容量: {format_size(free)}")
    print(f"変換する画像: {len(todo)} 枚（元の画像 {format_size(total_size(todo))}）"
          f"  変換済み {len(expected) - len(todo)} 枚、変換しない形式 {len(images) - len(expected)} 枚")

    status = 0
    if todo:
        pool = ProcessPoolExecutor(max_workers=max(1, args.workers), initializer=init_worker)
        try:
            status = convert_all(args, pool, expected, todo, free)
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            print("中断しました。もう一度実行すると、続きから変換します")
            return EXIT_INTERRUPTED
        pool.shutdown()
    if args.estimate:
        return status

    done = [dest for dest in expected if os.path.exists(dest)]
    print(f"変換済み: {len(done)} 枚  元の画像 {format_size(total_size(expected[d] for d in done))}"
          f" → 変換した画像 {format_size(total_size(done))}")
    if args.clean:
        clean(previews, folders, expected)
    return status


if __name__ == "__main__":
    sys.exit(main())
