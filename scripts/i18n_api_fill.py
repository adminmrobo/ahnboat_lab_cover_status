"""수집 때 홈페이지 공지·카드 글과 지식 색인 개념 이름 중 번역이 빠진 것을 Claude API로 채운다.
저장소 Secrets에 ANTHROPIC_API_KEY 가 없으면 아무것도 하지 않고 끝난다(실행 기록에 '건너뜀').
- 공지 제목·카드 제목·소개·분류 이름 → data/i18n/site.json (6개 언어, Haiku)
- 영어 이름 없는 지식 색인 개념 → data/i18n/concept_en.json (정의·이웃 개념으로 추정, 다음 지도 만들기 때 반영)
개인 정보는 출력하지 않는다."""
import csv, collections, json, os, re

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
H = re.compile("[\uac00-\ud7a3]")
OK = {"zh": re.compile("[\u4e00-\u9fff]"), "ja": re.compile("[\u3040-\u30ff\u4e00-\u9fff]"), "ru": re.compile("[\u0400-\u04ff]")}
NAMES = {"en": "English", "zh": "Simplified Chinese", "ja": "Japanese (です・ます)", "ru": "Russian",
         "uz": "Uzbek (Latin script, ʻ U+02BB, ʼ U+02BC)", "vi": "Vietnamese"}
SKIP = {"repo_url", "site_url", "thumb", "url", "repo", "slug", "id", "path", "image", "link"}


def load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def strings():
    need = set()
    for f in ("notices_auto.csv", "notices.csv"):
        fp = os.path.join(DATA, f)
        if not os.path.exists(fp):
            continue
        for r in csv.DictReader(open(fp, encoding="utf-8-sig")):
            t = (r.get("제목") or "").strip(); m = re.match(r"^(업데이트|새 콘텐츠 공개) — (.+)$", t)
            for x in ([m.group(1), m.group(2)] if m else [t]):
                if x and H.search(x):
                    need.add(x)

    def walk(x, k=None):
        if isinstance(x, str):
            s = x.strip()
            if k not in SKIP and H.search(s) and len(s) < 1500 and "http" not in s:
                need.add(s)
        elif isinstance(x, list):
            for y in x: walk(y, k)
        elif isinstance(x, dict):
            for kk, y in x.items(): walk(y, kk)
    for f in ("catalog.json", "hub_meta.json", "portfolio.json", "haru_lab.json"):
        walk(load(os.path.join(DATA, f), {}))
    return need


def ask(c, model, system, obj, thinking):
    m = c.messages.create(model=model, max_tokens=16000, thinking=thinking, system=system,
                          messages=[{"role": "user", "content": json.dumps(obj, ensure_ascii=False)}])
    t = "".join(b.text for b in m.content if b.type == "text")
    try:
        return json.JSONDecoder().raw_decode(t[t.find("{"):])[0]
    except Exception:
        return {}


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("API 번역 채움: 건너뜀(ANTHROPIC_API_KEY 없음)"); return
    import anthropic
    c = anthropic.Anthropic()
    p = os.path.join(DATA, "i18n", "site.json"); D = load(p, {"str": {}}); S = D.setdefault("str", {})
    need = strings()
    G = {k: S.get(k, {}) for k in ("조수 하루", "박사", "주판봇", "초파리 연구원", "인턴 시아", "인턴 모아", "하루봇")}

    def bad(s, L):
        v = S.get(s, {}).get(L)
        return (not v) or bool(H.search(v.replace("한국어", ""))) or (L in OK and len(H.findall(s)) >= 4 and not OK[L].search(v))
    n = 0
    for L, nm in NAMES.items():
        lst = [s for s in need if bad(s, L)]
        gl = {k: v.get(L, k) for k, v in G.items()}
        for j in range(0, len(lst), 50):
            part = lst[j:j + 50]; inp = {"k%d" % i: s for i, s in enumerate(part)}
            d = ask(c, "claude-haiku-5-5",
                    "Translate every value of this JSON object (notice titles, card titles and descriptions of an educational AI/data/economics website) "
                    "from Korean into %s. Write it in %s script, no Korean. Keep numbers, symbols, English words, separators like ' — ' ' · ', and the same keys. "
                    "Fixed names: %s; X1, X2, X3 stay as is. Output only the JSON object." % (nm, nm, json.dumps(gl, ensure_ascii=False)),
                    inp, {"type": "disabled"})
            for k, v in d.items():
                if k in inp and isinstance(v, str) and v.strip() and not H.search(v) and (L not in OK or OK[L].search(v) or len(H.findall(inp[k])) < 4):
                    S.setdefault(inp[k], {})[L] = v; n += 1
    with open(p, "w", encoding="utf-8") as f:
        json.dump(D, f, ensure_ascii=False, separators=(",", ":"))
    print("API 번역 채움: 화면 글", n)

    # 지식 색인 개념 영어 이름
    o = load(os.path.join(DATA, "ontology.json"), {"nodes": [], "edges": []})
    cp = os.path.join(DATA, "i18n", "concept_en.json"); C = load(cp, {"map": {}, "by_ko": {}}); C.setdefault("by_ko", {})
    nodes = {x["id"]: x for x in o.get("nodes", [])}
    nb = collections.defaultdict(list)
    for e in o.get("edges", []):
        a, b = (e[0], e[1]) if isinstance(e, list) else (e.get("s") or e.get("source"), e.get("t") or e.get("target"))
        nb[a].append(b); nb[b].append(a)
    miss = [x for x in nodes.values() if (not x.get("en") or H.search(x["en"])) and x["ko"] not in C["by_ko"] and x["id"] not in C["map"]]
    k = 0
    for j in range(0, len(miss), 60):
        items = [{"id": x["id"], "ko": x["ko"], "def": x.get("def", "")[:160],
                  "neighbors": [nodes[y]["ko"] + (" (" + nodes[y]["en"] + ")" if nodes[y].get("en") else "") for y in nb[x["id"]][:6] if y in nodes]}
                 for x in miss[j:j + 60]]
        d = ask(c, "claude-sonnet-5-5",
                "You name knowledge-graph concepts in English. For each item, give a short standard English term (1-6 words) for the Korean concept, "
                "using its definition and neighboring concepts as context. Keep acronyms and proper nouns. Output only a JSON object {\"id\": \"English name\"} for every item.",
                items, {"type": "between_tools"})
        for i, v in d.items():
            if i in nodes and isinstance(v, str) and v.strip() and not H.search(v):
                C["map"][i] = v.strip(); C["by_ko"][nodes[i]["ko"]] = v.strip(); k += 1
    with open(cp, "w", encoding="utf-8") as f:
        json.dump(C, f, ensure_ascii=False, indent=1)
    print("API 번역 채움: 개념 영어 이름", k)


if __name__ == "__main__":
    main()
