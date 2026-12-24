"""Validate the archive and export searchable sections from reviewed Markdown."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
LECTURES = json.loads((ROOT / "data/lectures.json").read_text(encoding="utf-8"))
NOISE = "请不吝点赞 订阅 转发 打赏支持明镜与点点栏目"


def verify_file(item, key):
    path = ROOT / item[key]
    if key == "video" and path.stat().st_size != item["bytes"]:
        raise ValueError(f"{path} 大小不符，检查 git lfs pull")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != item[key + "_sha256"]:
        raise ValueError(f"{path} SHA-256 不符")
    return path


def sections(item):
    source = (ROOT / item["transcript"]).read_text(encoding="utf-8")
    if source.splitlines()[0] != "# " + item["title"]:
        raise ValueError(item["transcript"])
    toc = re.findall(r"^- \[(\d+:\d\d)　(.+?)\]\(#(s\d+)\)$", source, re.M)
    parts = re.split(r'<a id="(s\d+)"></a>\s*## ([^\n]+)\n', source)[1:]
    last = -1
    if not toc or len(parts) != 3 * len(toc):
        raise ValueError(f"{item['title']} 目录条数与分段不符")
    for index, (stamp, title, anchor) in enumerate(toc):
        ref, heading, body = parts[3 * index : 3 * index + 3]
        minutes, seconds = map(int, stamp.split(":"))
        start = minutes * 60 + seconds
        if (
            ref != anchor
            or anchor != f"s{index+1:02}"
            or heading != title
            or not body.strip()
            or seconds >= 60
            or not last < start < item["duration_s"]
        ):
            raise ValueError(f"{item['title']} 分段异常 {stamp} {heading}")
        last = start
        yield dict(
            lecture=item["id"],
            section=anchor,
            title=title,
            start_s=start,
            source=item["url"],
            markdown=item["transcript"] + "#" + anchor,
            text=body.strip(),
        )


def export(media):
    urls = re.findall(
        r"^\s*(https?://\S+)",
        (ROOT / "video_sources.md").read_text(encoding="utf-8"),
        re.M,
    )
    if [a["url"] for a in LECTURES] != urls:
        raise ValueError("核对来源清单的顺序和链接")
    records = []
    drafts = BUILD / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    report = ["lecture\tnoise_removed\t黄荣_candidates\tsections"]
    for index, item in enumerate(LECTURES, 1):
        if (
            item["id"] != f"{index:02}"
            or Path(item["video"]).stem + "_sentences.txt" != Path(item["raw"]).name
        ):
            raise ValueError(item["id"])
        if media:
            video = verify_file(item, "video")
            duration = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(video),
                ],
                text=True,
            )
            if abs(float(duration) - item["duration_s"]) > 0.01:
                raise ValueError(f"{video} 时长不符")
        raw = verify_file(item, "raw").read_text(encoding="utf-8-sig")
        clean = raw.replace(NOISE, "").translate(str.maketrans(",?!", "，？！"))
        draft = re.sub(r"(?<=[。！？])\s*", "\n", clean.strip())
        (drafts / (item["id"] + ".txt")).write_text(
            draft.rstrip() + "\n", encoding="utf-8"
        )
        reviewed = list(sections(item))
        records.extend(reviewed)
        report.append(
            f"{item['id']}\t{raw.count(NOISE)}\t{raw.count('黄荣')}\t{len(reviewed)}"
        )
    (BUILD / "review.tsv").write_text("\n".join(report) + "\n", encoding="utf-8")
    with (BUILD / "sections.jsonl").open("w", encoding="utf-8") as output:
        for row in records:
            print(json.dumps(row, ensure_ascii=False), file=output)
    print(f"{len(LECTURES)} 讲，{len(records)} 个分段 → {BUILD}")


def frame(lecture, stamp):
    item = next(a for a in LECTURES if a["id"] == lecture)
    if not re.fullmatch(r"\d{2}:[0-5]\d", stamp):
        raise ValueError("时间格式 MM:SS")
    minutes, seconds = map(int, stamp.split(":"))
    start = 60 * minutes + seconds
    if start >= item["duration_s"]:
        raise ValueError("超过视频时长")
    path = verify_file(item, "video")
    BUILD.mkdir(exist_ok=True)
    dest = BUILD / f"{lecture}-{start}s.png"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            str(start),
            "-i",
            str(path),
            "-frames:v",
            "1",
            str(dest),
        ],
        check=True,
    )
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--media", action="store_true", help="同时核验视频哈希与时长")
    group.add_argument(
        "--frame", nargs=2, metavar=("ID", "MM:SS"), help="截取指定时间的画面"
    )
    args = parser.parse_args()
    if args.frame:
        frame(*args.frame)
    else:
        export(args.media)
