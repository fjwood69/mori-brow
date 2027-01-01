"""Print the newest Windows Stable version that most PCs already have.

The Stable channel also lists early builds of the next milestone at 0-1%, so "newest" alone is wrong.
"""
import json
import urllib.request

URL = ("https://versionhistory.googleapis.com/v1/chrome/platforms/{}/channels/stable"
       "/versions/all/releases?filter=endtime=none")


def rolled_out(platform: str) -> set[str]:
    with urllib.request.urlopen(URL.format(platform), timeout=30) as r:
        return {x["version"] for x in json.load(r)["releases"] if x.get("fraction", 0) >= 0.5}


both = rolled_out("win64") & rolled_out("win_arm64")
print(max(both, key=lambda v: tuple(map(int, v.split(".")))))
