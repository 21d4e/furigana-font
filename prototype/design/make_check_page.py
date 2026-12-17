"""Throwaway: one self-contained page that runs the run-boundary probe and the tape machine in whatever browser opens it.
usage: make_check_page.py base.ttf out.html   (needs build/tape.ttf and build/tape.ttf.expect.json from tape_vm.py check)"""
import base64
import json
import subprocess
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

base, out = sys.argv[1:3]
here, build = Path(__file__).parent, Path(__file__).parent.parent / "build"
# line -> what Chromium 1243 (this container) gave
LINES = {
    "手を上げる。山に上る": "手 | を | 上 | げる。 | 山 | に | 上 | る",
    "東京タワーの人は時にABCと言う。": "東京 | タワーの | 人 | は | 時 | に | ABC | と | 言 | う。",
    "「学校」へ行く!一月一日二六年": "「学校」 | へ | 行 | く! | 一月一日二六年",
    "行く、山。川「は」人": "行 | く、 | 山。川「 | は」 | 人",
    "カのタでワーの": "カのタでワーの",
    "山川": "山川",
    "山川山": "山川山",
    "山る": "山 | る",
    "る山": "る | 山",
    "山る山": "山 | る | 山",
    "3本": "3本",
    "3本山": "3本山",
    "山3本": "山3本",
    "山、3本": "山、3本",
    "は3本": "は3 | 本",
    "る、3本": "る、3 | 本",
    "は「3本」": "は「3 | 本」",
    "10本の木、3日。": "10本 | の | 木、3日。",
}
subprocess.run([sys.executable, here / "probe_font.py", base, build / "probe.ttf", "".join(LINES)], check=True)
plain = TTFont(build / "probe.ttf")
del plain["GSUB"]
plain.save(build / "probe-plain.ttf")
b64 = lambda p: base64.b64encode((build / p).read_bytes()).decode()  # noqa: E731
expect = json.loads((build / "tape.ttf.expect.json").read_text())
html = (here / "check_page.html").read_text()
for key, value in {"%PROBE%": b64("probe.ttf"), "%PLAIN%": b64("probe-plain.ttf"), "%TAPE%": b64("tape.ttf"),
                   "%LINES%": json.dumps(LINES, ensure_ascii=False), "%EXPECT%": json.dumps(expect, ensure_ascii=False)}.items():  # fmt: skip
    html = html.replace(key, value)
Path(out).write_text(html)
print(out, len(html), "bytes")
