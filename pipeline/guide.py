"""지침을 빠짐없이 읽게 나눠 보여 준다: python3 pipeline/guide.py YYYY-MM-DD [조각 번호 | --check]
번호가 없으면 조각 목록, 번호를 주면 그 조각과 끝에 확인 번호가 나온다. 확인 번호는 talk_manual.json 의 그날(D)에
"read": {"1": "…", …} 로 적고 check_talk.py 가 대조한다. 조각의 내용이나 날짜가 바뀌면 번호도 바뀐다.
확인 번호는 '조각을 열었다'는 표시일 뿐이다. 이해하고 지켰는지는 eye.obey 와 글이 보여 준다."""
import hashlib, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); GUIDE = f"{ROOT}/model/style_guide.md"
MAX = 24000   # 한 번에 보여 줄 크기(바이트). 이보다 크면 화면에서 잘릴 수 있다
def pieces():
    """소제목 사이에서만 나눈다. 본보기 글의 '## '에서는 나누지 않는다."""
    out, cur = [], ""
    for x in re.split(r"(?m)^(?=#{1}(?:##)? )", open(GUIDE, encoding="utf-8").read()):
        if cur and len((cur + x).encode()) > MAX: out.append(cur); cur = ""
        cur += x
    return out + ([cur] if cur else [])
def code(D, x): return hashlib.sha256(f"{D}\n{x}".encode()).hexdigest()[:5]
def missing(D, read):
    """안 읽었거나 읽은 뒤 내용이 바뀐 조각 번호."""
    read = read if isinstance(read, dict) else {}
    return [n for n, x in enumerate(pieces(), 1) if read.get(str(n)) != code(D, x)]
if __name__ == "__main__":
    D = sys.argv[1]; P = pieces(); a = sys.argv[2] if len(sys.argv) > 2 else ""
    if a == "--check":
        no = missing(D, (json.load(open(f"{ROOT}/model/talk_manual.json", encoding="utf-8")).get(D) or {}).get("read")); print(f"안 읽은 조각: {no}" if no else "모두 읽음"); sys.exit(1 if no else 0)
    if not a:
        print(f"지침은 {len(P)}조각이다. python3 pipeline/guide.py {D} 1 부터 {len(P)} 까지 하나씩 읽는다.")
        for n, x in enumerate(P, 1): print(f"  {n}: " + " / ".join(re.sub(r"^#+ ", "", t)[:28] for t in re.findall(r"(?m)^#(?:##)? .*", x)))
        sys.exit()
    if not a.isdigit() or not 1 <= int(a) <= len(P): sys.exit(f"조각 번호는 1~{len(P)}")
    print(P[int(a) - 1].rstrip()); print(f"\n[확인 번호 {a}/{len(P)}] {code(D, P[int(a) - 1])}")
