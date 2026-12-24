"""Publish this archive to GitHub one verified LFS object at a time."""

import argparse
import json
import shutil
import subprocess
import sys
from urllib.request import Request, urlopen

from archive import LECTURES, ROOT, verify_file

REPO = "https://github.com/pu-007/JinYongWuXia.git"


AUTH = []


def git(*args, capture=True):
    command = [
        "git",
        "-c",
        "lfs.concurrenttransfers=1",
        "-c",
        "lfs.activitytimeout=300",
    ]
    result = subprocess.run(
        [*command, *AUTH, *args],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )
    return (result.stdout or "").strip()


def available(items):
    # A public LFS download batch reports existence without transferring video data.
    objects = [{"oid": a["video_sha256"], "size": a["bytes"]} for a in items]
    mime = "application/vnd.git-lfs+json"
    request = Request(
        REPO + "/info/lfs/objects/batch",
        json.dumps({"operation": "download", "objects": objects}).encode(),
        headers={"Content-Type": mime, "Accept": mime},
    )
    with urlopen(request, timeout=30) as response:
        results = {a["oid"]: a for a in json.load(response)["objects"]}
    found = set()
    for obj in objects:
        result = results[obj["oid"]]
        if result.get("error", {}).get("code") == 404:
            continue
        if (
            "error" in result
            or result.get("size") != obj["size"]
            or "download" not in result.get("actions", {})
        ):
            raise ValueError("无法确认远端对象 " + obj["oid"])
        found.add(obj["oid"])
    return found


def pointer(item):
    return (
        "version https://git-lfs.github.com/spec/v1\n"
        f"oid sha256:{item['video_sha256']}\nsize {item['bytes']}"
    )


def published(item, ref):
    path = item["video"]
    if not git("ls-tree", ref, "--", path):
        return False
    if git("show", f"{ref}:{path}") != pointer(item):
        raise ValueError(f"{ref} 的视频指针与清单不符 {path}")
    return True


def push():
    git("push", "origin", "HEAD:refs/heads/main", capture=False)


def prepare():
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError("请先处理工作区改动并切换到 main")
    git("fetch", "origin", "refs/heads/main:refs/remotes/origin/main", capture=False)
    git("merge-base", "--is-ancestor", "origin/main", "HEAD")
    # A stopped push may have left one local, verified video commit.
    if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
        changed = git("diff", "--name-only", "-z", "origin/main", "HEAD").rstrip("\0")
        pending = next((a for a in LECTURES if a["video"] == changed), None)
        if (
            not pending
            or git("rev-list", "--count", "origin/main..HEAD") != "1"
            or not published(pending, "HEAD")
            or not available([pending])
        ):
            raise ValueError("请先处理 main 上待推送的提交")
        push()


def upload(item, exists):
    path = item["video"]
    oid = item["video_sha256"]
    tracked = published(item, "HEAD")
    if tracked and exists:
        print("已发布，跳过")
        return
    video = verify_file(item, "video")
    # Populate the LFS store without changing the index if interrupted.
    with video.open("rb") as stream:
        result = subprocess.run(
            ["git", "lfs", "clean", "--", path],
            cwd=ROOT,
            stdin=stream,
            stdout=subprocess.PIPE,
            check=True,
            text=True,
        )
    if result.stdout.strip() != pointer(item):
        raise ValueError("生成的指针与清单不符")
    if not exists:
        git("lfs", "push", "--object-id", "origin", oid, capture=False)
        if oid not in available([item]):
            raise ValueError("等待 GitHub 确认后重新运行")
    if not tracked:
        git("add", "-f", "--", path)
        try:
            if git("show", ":" + path) != pointer(item):
                raise ValueError("请检查 Git LFS 配置")
            git(
                "commit",
                "--only",
                "-m",
                f"归档第 {item['id']} 讲视频",
                "--",
                path,
                capture=False,
            )
        finally:
            git("restore", "--staged", "--", path)
        push()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--status", action="store_true", help="只查询 GitHub LFS 对象状态"
    )
    parser.add_argument(
        "--only",
        nargs="+",
        choices=[a["id"] for a in LECTURES],
        help="指定讲次，例如 01 06",
    )
    args = parser.parse_args()
    items = [a for a in LECTURES if not args.only or a["id"] in args.only]
    if not args.status:
        if git("remote", "get-url", "--push", "origin") not in (
            REPO,
            REPO.removesuffix(".git"),
        ):
            raise ValueError("origin 应指向 " + REPO)
        if (
            shutil.which("gh")
            and subprocess.run(
                ["gh", "auth", "status", "--active", "--hostname", "github.com"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        ):
            AUTH.extend(
                [
                    "-c",
                    "credential.https://github.com.helper=",
                    "-c",
                    "credential.https://github.com.helper=!gh auth git-credential",
                ]
            )
        prepare()
    found = available(items)
    for item in items:
        exists = item["video_sha256"] in found
        status = "LFS 已接收" if exists else "LFS 待上传"
        print(item["id"], item["title"], status, flush=True)
        if not args.status:
            upload(item, exists)
    if args.status:
        print(f"LFS 已接收 {len(found)}/{len(items)}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("已停止，可重跑原命令继续。")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"{error}。处理后可重跑原命令继续。")
