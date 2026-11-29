#!/usr/bin/env python3
"""언어별·온톨로지 마지막 업데이트 날짜 — data/lang_dates.json

저장소마다 언어의 대표 파일(repos.json i18n.first_path: 첫 페이지)과 지식 색인(kg/ 폴더, 없으면 색인이 붙은 첫 원본 페이지)에
대해 GitHub 커밋 기록에서 마지막으로 바뀐 날짜를 찾는다.
저장소가 그대로면(pushed_at 같음) 다시 묻지 않는다. API 남은 횟수가 적으면 멈추고 다음 수집 때 이어 간다.

  GITHUB_TOKEN=... python3 scripts/lang_dates.py
"""
import datetime as dt
import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "lang_dates.json")
OWNER = "adminmrobo"
KST = dt.timezone(dt.timedelta(hours=9))


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


class Api:
    def __init__(self, token):
        self.token, self.left = token, 9999

    def last_commit(self, repo, path, branch):
        q = "https://api.github.com/repos/%s/%s/commits?per_page=1&sha=%s&path=%s" % (
            OWNER, repo, urllib.parse.quote(branch or "main"), urllib.parse.quote(path))
        r = urllib.request.Request(q, headers={"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
                                               "User-Agent": "ahnboat-lang-dates"})
        try:
            with urllib.request.urlopen(r, timeout=60) as resp:
                self.left = int(resp.headers.get("X-RateLimit-Remaining", self.left))
                arr = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code in (404, 409, 422):
                return None
            raise
        if not arr:
            return None
        d = arr[0]["commit"]["committer"]["date"]
        return dt.datetime.fromisoformat(d.replace("Z", "+00:00")).astimezone(KST).strftime("%Y-%m-%d")


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN 없음 — 건너뜀"); return
    api = Api(token)
    repos = load(os.path.join(ROOT, "data", "repos.json"), [])
    doc = load(OUT, {"repos": {}})
    prev = doc.get("repos", {})
    out, asked, stopped = {}, 0, False
    for e in repos:
        n = e["repo"]
        p = prev.get(n)
        if p and p.get("pushed_at") == e.get("pushed_at"):
            out[n] = p; continue
        if stopped or api.left < 150:
            stopped = True
            if p: out[n] = p
            continue
        fp = (e.get("i18n") or {}).get("first_path") or {}
        rec = {"pushed_at": e.get("pushed_at"), "langs": {}, "onto": None}
        try:
            for L, path in fp.items():
                rec["langs"][L] = api.last_commit(n, path, e.get("default_branch")); asked += 1
            o = e.get("ontology") or {}
            if o.get("pages_with_kg"):
                d = api.last_commit(n, "kg", e.get("default_branch")); asked += 1
                if not d and o.get("kg_links"):
                    first = urllib.parse.unquote(o["kg_links"][0].split("#")[0].replace(e.get("pages_url") or "", ""))
                    d = api.last_commit(n, ((e.get("pages_path") or "").strip("/") + "/" + first).lstrip("/"), e.get("default_branch")); asked += 1
                rec["onto"] = d
        except Exception as ex:
            print("  건너뜀", n, ex)
            if p: out[n] = p
            continue
        out[n] = rec
    doc = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
           "note": "언어별 대표 파일(첫 페이지)과 지식 색인(kg/ 또는 색인이 붙은 첫 페이지)의 마지막 커밋 날짜(KST)",
           "repos": dict(sorted(out.items(), key=lambda x: x[0].lower()))}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print("언어별 날짜: 새로 물은 횟수 %d · 저장소 %d%s" % (asked, len(out), " · API 한도로 일부는 다음 수집 때" if stopped else ""))


if __name__ == "__main__":
    main()
