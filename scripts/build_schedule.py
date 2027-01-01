#!/usr/bin/env python3
"""Ahn's Schedule 데이터 — 공개 콘텐츠(data/catalog.json)를 지금 상태에 따라 셋으로 나눠 data/schedule.json 에 쓴다.

  todo  곧 시작할 일 = 공개됐지만 외국어 번역이 아직 하나도 없는 저장소
  doing 진행 중      = 번역이나 온톨로지(지식 색인)가 일부만 된 저장소 (진행률 = 언어 6개와 온톨로지의 평균)
  done  완료         = 6개 외국어 번역 + 모든 원본 페이지의 온톨로지 + 번역판의 온톨로지까지 다 된 저장소
날짜 = 그 저장소의 언어별 첫 페이지·지식 색인 가운데 가장 늦은 커밋 날짜(lang_dates.json), 없으면 마지막 푸시 날짜(KST).
저장소 하나를 한 건으로 센다. 표지 현황 수집(scan.yml) 때마다 다시 만들므로 손으로 고치지 않는다.
"""
import datetime as dt
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
FOREIGN = ["en", "zh", "ja", "uz", "ru", "vi"]
KST = dt.timezone(dt.timedelta(hours=9))
SKIP_CATS = {"연구실 운영"}              # 갤러리·타이머·방문록 같은 운영 도구는 일정이 아니다
SKIP_REPOS = {"adminmrobo.github.io", "ahnboat_lab_cover_status"}   # 전체 목록·관리 페이지


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def repo_of(it):
    m = re.search(r"github\.com/[^/]+/([^/?#]+)", it.get("repo_url") or "")
    return m.group(1) if m else None


def judge(e):
    """(상태, 진행률)"""
    pages = (e.get("i18n") or {}).get("pages") or {}
    onto = e.get("ontology") or {}
    base = pages.get("ko") or max(pages.values())
    lang = [min(1.0, pages.get(l, 0) / base) for l in FOREIGN]
    src = min(1.0, (onto.get("pages_with_kg") or 0) / (onto.get("pages_total") or 1))
    by = onto.get("by_lang") or {}
    # 번역판의 지식 색인: 언어마다 읽어 본 쪽 가운데 색인이 있는 비율
    tr = [(by[l]["kg"] / by[l]["checked"]) if by.get(l, {}).get("checked") else 0.0 for l in FOREIGN]
    if not any(lang):
        return "todo", None
    if min(lang) >= 1 and onto.get("status") == "full" and min(tr) >= 1:
        return "done", None
    p = (sum(lang) / 6 + (src + sum(tr) / 6) / 2) / 2
    return "doing", min(99, int(p * 100))


def date_of(e, ld):
    d = ld.get(e["repo"]) or {}
    days = [x for x in list((d.get("langs") or {}).values()) + [d.get("onto")] if x]
    if days:
        return max(days)
    return dt.datetime.fromisoformat(e["pushed_at"].replace("Z", "+00:00")).astimezone(KST).strftime("%Y-%m-%d")


def main():
    repos = {e["repo"]: e for e in load("repos.json")}
    ld = load("lang_dates.json").get("repos", {})
    out = {"todo": [], "doing": [], "done": []}
    seen = set()
    for it in load("catalog.json")["items"]:
        name = repo_of(it)
        e = repos.get(name)
        if not e or name in seen or name in SKIP_REPOS or it.get("cat") in SKIP_CATS:
            continue
        if not ((e.get("i18n") or {}).get("pages")):   # 새 주소로 옮겨 간 빈 저장소
            continue
        seen.add(name)
        s, p = judge(e)
        row = {"title": it["title"], "cat": it["cat"], "date": date_of(e, ld), "site_url": it["site_url"], "repo_url": it["repo_url"], "langs": it.get("langs") or []}
        if p is not None:
            row["progress"] = p
        out[s].append(row)
    for v in out.values():
        v.sort(key=lambda r: r["title"])
        v.sort(key=lambda r: r["date"], reverse=True)
    res = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d"), **out}
    with open(os.path.join(DATA, "schedule.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print("일정:", {k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main()
