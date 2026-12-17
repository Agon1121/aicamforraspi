"""OCR 원문에서 식을 추출한다. 허용된 토큰만 직접 계산하며 문자열을 실행하지 않는다."""
import re
import sys
from pathlib import Path
from fractions import Fraction

MATH = re.compile(r"\$\$(.*?)\$\$|(?<!\\)\$([^$\n]+)\$|\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-z]|[+*/^()-]")
NUM = r"[+-]?\d+(?:\.\d+|/\d+)?"
TRANSLATE = str.maketrans({"−":"-", "×":"*", "÷":"/", "²":"^2", "³":"^3", "＝":"="})


def equations(markdown):
    for match in MATH.finditer(markdown):
        text = next(s for s in match.groups() if s is not None)
        if re.search(r"=|＝|\\(?:int|lim|frac\{d\})|[fgh]['′]\s*\(|d/dx",text):
            yield text.strip()
    # 한국어 문장 안과 독립된 줄의 수식. 부등식의 일부를 등식으로 자르지 않는다.
    for line in MATH.sub("\n", markdown).splitlines():
        line = re.sub(r"^\s*(?:#+\s*|\d+[.)]\s+)", "", line)
        for part in re.split(r"[가-힣,;。]", line):
            if re.search(r"=|＝|\\(?:int|lim|frac\{d\})|[fgh]['′]\s*\(|d/dx",part):
                yield part.strip().removesuffix(".")


def normalize(text):
    s = text.translate(TRANSLATE)
    s = re.sub(r"\\(?:mathbf|mathrm|mathit|boldsymbol)\s*\{\s*([a-z])\s*\}", r"\1", s)
    for mark in (r"\left", r"\right", r"\,", r"\!", r"\;", r"\quad"):
        s = s.replace(mark, "")
    s = s.replace(r"\cdot","*").replace(r"\times","*").replace("**","^")
    if len(s)>180 or re.search(r"\d\s+\d",s):
        raise ValueError
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{(\d+)\}", r"((\1)/\2)", s)
    s = re.sub(r"\^\{(\d+)\}", r"^\1", s)
    if re.search(r"\d\(\([0-9]+\)/[0-9]+\)",s):
        raise ValueError  # 대분수를 곱셈으로 읽지 않는다.
    if s.count("=")!=1 or len(set(re.findall("[a-z]",s)))!=1:
        raise ValueError
    return s


class Parser:
    """유리계수, 단일 문자, 괄호와 사칙연산 및 작은 자연수 지수."""
    def __init__(self, source, var):
        import sympy as sp
        self.sp, self.var = sp, var
        tokens = TOKEN.findall(source)
        if not tokens or "".join(tokens)!=source or len(tokens)>70 or max(map(len,tokens))>14:
            raise ValueError
        self.stream = iter(tokens)
        self.advance()

    def advance(self):
        old = getattr(self, "current", None)
        self.current = next(self.stream, "")
        return old

    def atom(self):
        token = self.advance()
        if token == "(":
            val = self.expr()
            if self.advance()!=")":
                raise ValueError
        elif token == str(self.var):
            val = self.var
        elif token and token[0].isdigit():
            val = self.sp.Rational(token)
        else:
            raise ValueError
        if self.current=="^":
            self.advance()
            exponent = self.advance()
            if exponent not in ("1","2","3","4"):
                raise ValueError
            val = val**int(exponent)
        return val

    def term(self):
        sign = self.advance() if self.current in ("+","-") else "+"
        val = self.atom()
        if sign=="-":
            val = -val
        while self.current in ("*", "/", "(", str(self.var)):
            op = self.advance() if self.current in ("*", "/") else "*"
            if op=="/":
                if not self.current.isdigit() and not re.fullmatch(r"\d+\.\d+", self.current):
                    raise ValueError
                div = self.atom()
                if div == 0 or self.current in ("(", str(self.var)):
                    raise ValueError
                val /= div
            else:
                val *= self.atom()
        return val

    def expr(self):
        val = self.term()
        while self.current in ("+", "-"):
            op = self.advance()
            term = self.term()
            val = val + term if op=="+" else val - term
        poly = self.sp.Poly(val, self.var, domain="QQ")
        if poly.degree()>4 or any(max(int(c.p).bit_length(),int(c.q).bit_length())>96 for c in poly.all_coeffs()):
            raise ValueError
        return val

    def parse(self):
        val = self.expr()
        if self.current:
            raise ValueError
        return val


def calculate(raw):
    import sympy as sp
    eq = normalize(raw)
    var = sp.Symbol(re.search("[a-z]",eq).group(), real=True)
    left,right = (Parser(s,var).parse() for s in eq.split("="))
    poly = sp.Poly(left-right,var,domain="QQ")
    if poly.is_zero:
        return "항등식 · 모든 실수", None
    roots = sp.polys.polytools.real_roots(poly, multiple=False)
    if not roots:
        return "실근 없음", None
    values = []
    for root, mult in roots:
        diff = left.subs(var,root)-right.subs(var,root)
        ok = sp.simplify(diff)==0
        label = f"{var} = {root}" + (f" ({mult}중근)" if mult>1 else "")
        values.append(label + ("  [대입 일치]" if ok else "  [검산 미확정]"))
    if poly.degree()==2 and sum(m for _,m in roots)==2:
        values.append(f"두 근의 합 = {-poly.nth(1)/poly.nth(2)}")
    rational = [str(r) for r,_ in roots if r.is_Rational]
    return "\n".join(values), (str(var),rational) if len(rational)==len(roots) else None


def evaluate(folder):
    import json
    from symbolic import analyze
    reports, keys = [], []
    functions = {}
    for i,page in enumerate(sorted(folder.glob("page-*.md")),1):
        markdown = page.read_text(encoding="utf-8")
        for raw in equations(markdown):
            if len(reports)>=12:
                reports.append("추가 식은 계산 한도 초과")
                keys.append(None)
                break
            try:
                result, key = calculate(raw)
                raw = normalize(raw)
                total = re.search(r"두 근의 합 = (\S+)",result)
                if total and re.search(r"두\s*근의\s*합을\s*구",markdown):
                    key = ("sum",[total[1]])
            except (ArithmeticError,ValueError,NotImplementedError):
                try:
                    result, key = analyze(raw,functions), None
                except (ArithmeticError,ValueError,NotImplementedError,TypeError):
                    result, key = "자동 계산 범위 밖", None
            reports.append(f"[사진 {i}] {raw[:100]}\n{result}")
            keys.append(key)
    if reports:
        (folder/"math.txt").write_text("\n\n".join(reports),encoding="utf-8")
    if len(keys)==1 and keys[0]:
        (folder/"roots.json").write_text(json.dumps(keys[0]),encoding="utf-8")


def compare_answer(folder,answer):
    import json
    path = folder/"roots.json"
    if not path.exists():
        return ""
    var, roots = json.loads(path.read_text(encoding="utf-8"))
    text = answer.translate(TRANSLATE).replace("**","").replace("$","")
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^#{1,6}\s+", "", line.strip())
        if re.match(r"^(?:\d+번\s*)?(?:정답|답)(?:\s|:|$)",line):
            lines.append(line)
    if len(lines)!=1 or len(lines[0])>120:
        return ""
    if var=="sum":
        value = re.fullmatch(r"(?:\d+번\s*)?(?:정답|답)\s*:?\s*("+NUM+r")",lines[0])
        if not value:
            return ""
        try:
            equal = Fraction(value[1]) == Fraction(roots[0])
        except (ValueError,ZeroDivisionError):
            return "정답 수치 판독 실패"
        return "정답과 두 근의 합 일치" if equal else "주의 · 정답과 두 근의 합이 다릅니다."
    match = re.fullmatch(r"(?:\d+번\s*)?(?:정답|답)\s*:?\s*"+var+r"\s*=\s*("+NUM+r"(?:\s*,\s*"+NUM+r")*)",lines[0])
    if not match:
        return ""
    try:
        values = {Fraction(x.strip()) for x in match[1].split(",")}
    except (ValueError,ZeroDivisionError):
        return "정답 수치 판독 실패"
    return "제시한 해와 실근 집합 일치" if values==set(map(Fraction,roots)) else "주의 · 제시한 해와 전체 실근 집합이 다릅니다. 문제 조건을 확인하세요."


if __name__=="__main__":
    evaluate(Path(sys.argv[1]))
