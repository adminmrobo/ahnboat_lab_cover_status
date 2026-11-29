"""홈페이지 공지·카드 제목 중 사전(data/i18n/site.json)에 없는 한국어 제목을, 이미 올라간 그 콘텐츠의 언어판 <title>에서 가져와 채운다.
API 없이 동작한다. 언어판이 아직 없는 새 콘텐츠는 한국어로 남는다(번역 후 다음 수집 때 채워짐)."""
import csv, html, json, os, re, urllib.request

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
LANGS = ["en", "zh", "ja", "uz", "ru", "vi"]
H = re.compile("[가-힣]")


def repo_of(u):
    m = re.search(r"github\.io/([^/?#]+)", u or "") or re.search(r"github\.com/[^/]+/([^/?#]+)", u or "")
    return m.group(1) if m else None


def page_title(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ahnboat-i18n"})
        t = urllib.request.urlopen(req, timeout=15).read(200000).decode("utf-8", "ignore")
    except Exception:
        return None
    m = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
    s = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    return s if s and not H.search(s) else None


def main():
    p = os.path.join(DATA, "i18n", "site.json")
    D = json.load(open(p, encoding="utf-8")); S = D["str"]
    links = json.load(open(os.path.join(DATA, "i18n", "links.json"), encoding="utf-8"))
    want = {}   # 한국어 제목 → 저장소
    for f in ("notices_auto.csv", "notices.csv"):
        fp = os.path.join(DATA, f)
        if not os.path.exists(fp):
            continue
        for r in csv.DictReader(open(fp, encoding="utf-8-sig")):
            t = (r.get("제목") or "").strip(); m = re.match(r"^(업데이트|새 콘텐츠 공개) — (.+)$", t)
            if m: t = m.group(2)
            if t and H.search(t): want.setdefault(t, repo_of(r.get("링크")))
    cat = json.load(open(os.path.join(DATA, "catalog.json"), encoding="utf-8"))
    for it in cat.get("items", []):
        t = (it.get("title") or "").strip()
        if t and H.search(t): want.setdefault(t, repo_of(it.get("repo_url")) or repo_of(it.get("site_url")))
    added = 0
    for t, repo in want.items():
        have = S.get(t, {})
        miss = [l for l in LANGS if not have.get(l) or H.search(have[l])]
        if not miss or not repo or repo not in links:
            continue
        for l in miss:
            u = links[repo].get(l)
            if not u:
                continue
            s = page_title(u)
            if s:
                S.setdefault(t, {})[l] = s; added += 1
    with open(p, "w", encoding="utf-8") as f:
        json.dump(D, f, ensure_ascii=False, separators=(",", ":"))
    print("제목 번역 채움:", added)


if __name__ == "__main__":
    main()
