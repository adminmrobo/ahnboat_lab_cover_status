#!/usr/bin/env python3
"""표지 현황판(index.html)의 관리용 내용을 관리자 키로 잠근다.

잠그는 것
  - data/redraw_status.json   그림별 진행 상태
  - data/old_robot.json       옛 로봇 글·표정이 남은 저장소
  - data/external.json        GitHub 밖 시리즈
  - data/redraw.json 의 "prompt"  그림 지시문 (나머지 항목은 자동 수집이 읽으므로 평문 그대로)
  - thumbs/before/*, thumbs/refs/*  옛 그림과 기준 그림

결과
  - data/cover_lock.json.enc      위 내용 묶음 (hubcrypt 형식, 관리자 키)
  - thumbs/lock/<before|refs>/<파일>.enc   그림 (묶음 안의 그림 키로 AES-GCM, iv 12바이트 + 암호문)

평문을 올리면(예전처럼 커밋) 이 스크립트가 묶음에 합치고 평문을 지운다.
  - redraw_status / old_robot.repos / prompts: 같은 번호는 새 값으로 바꾸고, 없던 번호는 더한다.
  - external: id가 같은 줄은 바꾸고, 없던 줄은 더한다. {"id": "...", "_delete": true} 이면 지운다.
  - 상태·옛 로봇도 값에 "_delete": true 를 넣으면 지운다.
관리자 키는 환경 변수 HUB_KEY 에서 읽는다(현황판·관리실과 같은 키).
"""
import base64, glob, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubcrypt  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
BUNDLE = os.path.join(DATA, "cover_lock.json.enc")
LOCKDIR = os.path.join(ROOT, "thumbs", "lock")
IMG_DIRS = ["before", "refs"]


def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def upsert_dict(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and v.get("_delete"):
            dst.pop(k, None)
        else:
            dst[k] = v


def main():
    key = os.environ.get("HUB_KEY", "")
    if not key:
        raise SystemExit("HUB_KEY(관리자 키)가 없습니다.")

    if os.path.exists(BUNDLE):
        old_blob = open(BUNDLE, "rb").read()
        try:
            B = json.loads(hubcrypt.decrypt(old_blob, key))
        except Exception:
            raise SystemExit("data/cover_lock.json.enc 가 이 관리자 키로 풀리지 않습니다. 키가 바뀌었다면 관리실에서 옮긴 뒤 다시 실행하세요.")
        old_plain = json.dumps(B, ensure_ascii=False, sort_keys=True)
    else:
        B, old_plain = {}, None
    B.setdefault("v", 1)
    B.setdefault("status", {})
    B.setdefault("old_robot", {})
    B.setdefault("external", [])
    B.setdefault("prompts", {})
    if not B.get("imgkey"):
        B["imgkey"] = base64.b64encode(os.urandom(32)).decode()
    imgkey = base64.b64decode(B["imgkey"])
    removed = []

    # 1) 진행 상태
    p = os.path.join(DATA, "redraw_status.json")
    if os.path.exists(p):
        upsert_dict(B["status"], jload(p))
        os.remove(p); removed.append(p)

    # 2) 옛 로봇
    p = os.path.join(DATA, "old_robot.json")
    if os.path.exists(p):
        src = jload(p)
        repos = B["old_robot"].setdefault("repos", {})
        upsert_dict(repos, src.pop("repos", {}) or {})
        B["old_robot"].update(src)
        os.remove(p); removed.append(p)

    # 3) GitHub 밖 시리즈
    p = os.path.join(DATA, "external.json")
    if os.path.exists(p):
        src = jload(p)
        if isinstance(src, dict):
            src = src.get("items") or [src]
        idx = {x.get("id"): i for i, x in enumerate(B["external"])}
        for x in src:
            i = idx.get(x.get("id"))
            if x.get("_delete"):
                if i is not None:
                    B["external"][i] = None
            elif i is not None:
                B["external"][i] = x
            else:
                idx[x.get("id")] = len(B["external"])
                B["external"].append(x)
        B["external"] = [x for x in B["external"] if x]
        os.remove(p); removed.append(p)

    # 4) 그림 지시문 (redraw.json 의 나머지는 그대로 둔다)
    p = os.path.join(DATA, "redraw.json")
    if os.path.exists(p):
        items = jload(p)
        moved = 0
        for x in items:
            if "prompt" in x:
                B["prompts"][x["id"]] = x.pop("prompt")
                moved += 1
        if moved:
            with open(p, "w", encoding="utf-8") as f:
                f.write(jdump(items))
            print("그림 지시문 %d개를 잠금 묶음으로 옮김" % moved)

    # 5) 그림
    for d in IMG_DIRS:
        for src in sorted(glob.glob(os.path.join(ROOT, "thumbs", d, "*"))):
            if not os.path.isfile(src):
                continue
            name = os.path.basename(src)
            dst = os.path.join(LOCKDIR, d, name + ".enc")
            data = open(src, "rb").read()
            same = False
            if os.path.exists(dst):
                b = open(dst, "rb").read()
                try:
                    same = AESGCM(imgkey).decrypt(b[:12], b[12:], None) == data
                except Exception:
                    same = False
            if not same:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                iv = os.urandom(12)
                with open(dst, "wb") as f:
                    f.write(iv + AESGCM(imgkey).encrypt(iv, data, None))
            os.remove(src); removed.append(src)
    # 그림 목록 (페이지가 어떤 그림이 잠겨 있는지 알 수 있게, 묶음 안에만 둔다)
    B["images"] = {d: sorted(os.path.basename(x)[:-4] for x in glob.glob(os.path.join(LOCKDIR, d, "*.enc")))
                   for d in IMG_DIRS}

    new_plain = json.dumps(B, ensure_ascii=False, sort_keys=True)
    if new_plain != old_plain:
        with open(BUNDLE, "wb") as f:
            f.write(hubcrypt.encrypt(new_plain.encode("utf-8"), key))
        print("잠금 묶음을 새로 씀: 상태 %d · 옛 로봇 %d · 밖 시리즈 %d · 지시문 %d · 그림 %s"
              % (len(B["status"]), len(B["old_robot"].get("repos", {})), len(B["external"]), len(B["prompts"]),
                 {d: len(v) for d, v in B["images"].items()}))
    else:
        print("잠금 묶음 내용 변화 없음")
    print("지운 평문 %d개" % len(removed))


if __name__ == "__main__":
    main()
