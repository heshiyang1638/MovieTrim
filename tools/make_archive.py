"""Package dist/MovieTrim into a distributable zip."""

from __future__ import annotations

import os
import shutil
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "dist", "MovieTrim_v2")
ZIP_PATH = os.path.join(ROOT, "MovieTrim_v1.1_20261127.zip")

NOTE = (
    "电影截图去黑边 · Movie Trim\n"
    "============================\n\n"
    "用法：解压后双击 MovieTrim_v2/MovieTrim_v2.exe，免安装。\n"
    "把图片拖进窗口或点「添加图片」，确认预览后点「开始处理」。\n"
    "默认输出到原图目录，文件名加 _trimmed，不会覆盖原图。\n\n"
    "三种模式：智能（默认）/ 严格无损 / 精确重编码。\n"
    "PNG/BMP/TIFF 为像素级无损；JPEG 严格无损模式为零损失。\n\n"
    "自检：MovieTrim.exe --selftest （会在同目录生成 selftest.txt）\n"
    "完整说明见项目里的 README.md。\n"
)


def main():
    for name in ("selftest.txt", "selftest_ui.png", "settings.json"):
        path = os.path.join(APP_DIR, name)
        if os.path.isfile(path):
            os.remove(path)
            print("removed", name)
    for rel in ("dist/MovieTrim_old", "dist/MovieTrim_v2_old", "dist/MovieTrim", "build"):
        path = os.path.join(ROOT, rel)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            print("removed", rel)
    stale_zip = os.path.join(ROOT, "MovieTrim_v1.0_20261127.zip")
    if os.path.isfile(stale_zip):
        os.remove(stale_zip)
        print("removed old zip")

    start = time.time()
    count = 0
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for folder, _dirs, files in os.walk(APP_DIR):
            for name in files:
                full = os.path.join(folder, name)
                rel = os.path.relpath(full, os.path.dirname(APP_DIR))
                archive.write(full, "/".join(rel.split(os.sep)))
                count += 1
        archive.writestr("使用说明.txt", NOTE.encode("utf-8"))

    size = os.path.getsize(ZIP_PATH) / 1e6
    print(f"压缩包: {ZIP_PATH}")
    print(f"文件数 {count + 1}  体积 {size:.1f}MB  耗时 {time.time() - start:.1f}s")
    with zipfile.ZipFile(ZIP_PATH) as archive:
        print("顶层条目:", sorted({n.split("/")[0] for n in archive.namelist()}))
        print("完整性:", archive.testzip() or "无损坏")


if __name__ == "__main__":
    main()
