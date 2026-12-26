"""Prepare printable editions with Pandoc and Typst and check the archived PDFs."""

import argparse
import re
import subprocess
from archive import ROOT, BUILD, LECTURES, sections


def md(name):
    return (ROOT / name).read_text(encoding="utf-8")


def check():
    def pages(name):
        result = subprocess.check_output(
            ["pdftotext", "-raw", "-enc", "UTF-8", str(ROOT / name), "-"]
        )
        return ["".join(p.split()) for p in result.decode().rstrip("\f").split("\f")]

    book = pages("金庸与武侠小说·通识课复习资料.pdf")
    exam = pages("金庸与武侠小说·期末复习精编.pdf")
    open_book = pages("金庸与武侠小说·开卷预测题库.pdf")
    open_text = "".join(open_book)
    required = ("东邪、西毒、南帝、北丐、中神通", "人物和作品快速索引", "五行")
    if len(book) != 104 or len(exam) != 8 or len(open_book) < 10:
        raise ValueError("核对原版页码与开卷题库篇幅")
    if any(token not in open_text for token in required):
        raise ValueError("开卷题库缺少预期导航内容")
    if "<a id=" in open_text or "href=\"" in open_text:
        raise ValueError("开卷题库有未清理的 HTML 锚点")
    source = md("期末复习精编.md")
    citations = re.findall(r"(\d+) 页(?:\*\*)?　[“「](.+)[”」]$", source, re.M)
    if len(citations) != 22:
        raise ValueError("引文格式或数量变动")
    for number, quote in citations:
        if quote not in book[int(number) - 1] or not any(quote in p for p in exam):
            raise ValueError((number, quote))
    print(f"原版 104 页、短版 8 页、开卷版 {len(open_book)} 页，22 处短版引文核对通过")


def render(stem, contents, output=None):
    template = (ROOT / "scripts/style.typ").read_text(encoding="utf-8")
    body = subprocess.check_output(
        ["pandoc", "-f", "markdown-raw_html", "-t", "typst"], input=contents.encode()
    ).decode()
    source = BUILD / (stem + ".typ")
    source.write_text(template + "\n" + body, encoding="utf-8")
    command = ["typst", "compile", str(source)]
    if output is not None:
        command.append(str(output))
    subprocess.run(command, check=True)


def print_editions():
    BUILD.mkdir(exist_ok=True)
    topics = md("快速导图.mindmap.md").split("\n## ", 1)[1]
    chapters = ["# 快速导图\n\n## " + topics]
    outline = md("知识点提纲.md").split('<a id="lesson01"></a>')[1]
    outline = re.sub(r'<a id="lesson\d+"></a>|^\[回看本讲.*', "", outline, flags=re.M)
    chapters.append("# 知识点提纲\n\n" + outline)
    chapters.append("# 节目原稿")
    for item in LECTURES:
        chapters.append("## " + item["id"] + "　" + item["title"])
        for s in sections(item):
            minute, second = divmod(s["start_s"], 60)
            chapters.append(f"### {minute:02}:{second:02}　{s['title']}\n\n{s['text']}")
    render("十讲合订本", "\n\n".join(chapters))
    render("期末复习精编", md("期末复习精编.md"))
    render(
        "开卷预测题库",
        md("开卷预测题库.md"),
        ROOT / "金庸与武侠小说·开卷预测题库.pdf",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="核对已归档 PDF 与期末引文"
    )
    args = parser.parse_args()
    if args.check:
        check()
    else:
        print_editions()
