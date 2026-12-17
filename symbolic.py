"""유한한 수식 문법만 직접 읽는다. OCR 문자열을 파이썬 코드로 실행하지 않는다."""
import re

import sympy as sp

from equations import TRANSLATE

X = sp.Symbol("x", real=True)
OPS = {"abs":sp.Abs, "sin":sp.sin, "cos":sp.cos, "sqrt":sp.sqrt, "exp":sp.exp}
LEX = re.compile(r"sqrt|exp|abs|sin|cos|[a-z](?:_[1-9])?|\d+(?:\.\d+)?|[()+*/^-]")


def clean(raw):
    s = raw.translate(TRANSLATE).replace("′","'").replace("**","^")
    if len(s)>220 or re.search(r"\d\s+\d",s):
        raise ValueError
    s = re.sub(r"\\(?:left|right|,|;|!|quad)|\s+","",s)
    s = re.sub(r"\\(?:mathbf|mathrm|mathit|boldsymbol)\{([a-z])\}",r"\1",s)
    s = re.sub(r"\\(?:lvert|rvert|vert)", "|", s)
    s = s.replace(r"\cdot","*").replace(r"\times","*")
    s = re.sub(r"\\(sin|cos|exp)",r"\1",s)
    s = re.sub(r"(sin|cos|exp)([a-z])(?=$|[)+*/-])",r"\1(\2)",s)
    s = re.sub(r"\^\{(\d+)\}",r"^\1",s)
    s = re.sub(r"_\{([a-z1-9])\}",r"_\1",s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}",r"sqrt(\1)",s)
    for _ in range(3):
        s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}",r"((\1)/(\2))",s)
    s = re.sub(r"\|([^|]+)\|",r"abs(\1)",s)
    return s


class Reader:
    def __init__(self, source, functions):
        tokens = LEX.findall(source)
        if not tokens or "".join(tokens)!=source or len(tokens)>72 or max(map(len,tokens))>12:
            raise ValueError
        self.tokens = iter(tokens)
        self.functions = functions
        self.pop()

    def pop(self):
        prev = getattr(self,"token",None)
        self.token = next(self.tokens,"")
        return prev

    def factor(self):
        t = self.pop()
        if t == "(" or t in OPS or (t in self.functions and self.token=="("):
            if t != "(" and self.pop()!="(":
                raise ValueError
            v = self.expr()
            if self.pop()!=")":
                raise ValueError
            if t in OPS:
                v = OPS[t](v)
            elif t!="(":
                v = self.functions[t].subs(X,v)
        elif t and t[0].isdigit():
            v = sp.Rational(t)
        elif t and t[0].isalpha():
            if self.token=="(" and t in ("f","g","h"):
                raise ValueError
            v = sp.Symbol(t,real=True)
        else:
            raise ValueError
        if self.token=="^":
            self.pop()
            exponent = self.pop()
            if exponent not in ("1","2","3","4","5","6"):
                raise ValueError
            v = v**int(exponent)
        if sp.count_ops(v)>90 or any(abs(n)>10**60 for n in v.atoms(sp.Integer)):
            raise ValueError
        return v

    def term(self):
        sign = self.pop() if self.token in ("+","-") else "+"
        v = self.factor()
        if sign=="-":
            v = -v
        while self.token in ("*","/","(") or self.token[:1].isalpha():
            op = self.pop() if self.token in ("*","/") else "*"
            rhs = self.factor()
            if op=="/" and (rhs==0 or self.token[:1].isalpha() or self.token=="("):
                raise ValueError
            v = v/rhs if op=="/" else v*rhs
        return v

    def expr(self):
        v = self.term()
        while self.token in ("+","-"):
            op = self.pop()
            term = self.term()
            v = v+term if op=="+" else v-term
        return v

    def read(self):
        v = self.expr()
        if self.token or v.has(sp.nan,sp.zoo) or sp.count_ops(v)>90:
            raise ValueError
        return v


def analyze(raw, functions):
    s = clean(raw)
    def read(text):
        return Reader(text,functions).read()

    definition = re.fullmatch(r"([fgh])\(x\)=(.+)",s)
    if definition:
        name, body = definition.groups()
        sigma = re.fullmatch(r"\\sum_\{([a-z])=(\d)\}\^(\d)(.+)",body)
        if sigma:
            idx, low, high, expr = sigma.groups()
            if not 1<=int(low)<=int(high)<=6 or expr.count("_"+idx)!=1 or expr.count(idx)!=1:
                raise ValueError
            if not re.fullmatch(r"abs\(.+\)",expr):
                raise ValueError
            v = sum(read(expr.replace("_"+idx,"_"+str(i))) for i in range(int(low),int(high)+1))
        else:
            v = read(body)
        functions[name] = v
        if v.has(sp.Abs):
            return f"{name}(x) = {v}\n절댓값 내부의 영점은 미분 불가능 후보입니다. 좌우 미분계수를 비교해야 합니다."
        return f"{name}'(x) = {sp.factor(sp.diff(v,X))}"

    derivative = re.fullmatch(r"([fgh])'\((.+)\)",s)
    if derivative and derivative[1] in functions:
        v = functions[derivative[1]]
        if v.has(sp.Abs):
            raise ValueError
        return f"미분값 = {sp.diff(v,X).subs(X,read(derivative[2]))}"
    for prefix in ("((d)/(dx))","d/dx","diff"):
        if s.startswith(prefix):
            v = read(s[len(prefix):])
            if v.has(sp.Abs):
                raise ValueError
            return f"도함수 = {sp.factor(sp.diff(v,X))}"

    integral = re.fullmatch(r"\\int(?:_(?:\{(-?\d+)\}|(\d))\^(?:\{(-?\d+)\}|(\d)))?(.+)dx",s)
    if integral:
        a,b,c,d,expr = integral.groups()
        v = read(expr)
        if a or b:
            result = sp.integrate(v,(X,int(a or b),int(c or d)))
            if result.has(sp.Integral,sp.nan,sp.zoo,sp.oo,-sp.oo):
                raise ValueError
            return f"정적분 = {result}"
        antiderivative = sp.integrate(v,X)
        if antiderivative.has(sp.Integral) or sp.simplify(sp.diff(antiderivative,X)-v)!=0:
            raise ValueError
        return f"부정적분 = {antiderivative} + C  [미분 일치]"

    limit = re.fullmatch(r"\\lim_\{x(?:\\to|\\rightarrow|→)(-?\d+|[+-]?\\infty)(?:\^([+-]))?\}(.+)",s)
    if limit:
        target,side,expr = limit.groups()
        v = read(expr)
        if target.endswith("infty"):
            return f"극한 = {sp.limit(v,X,-sp.oo if target.startswith('-') else sp.oo)}"
        if side:
            return f"단측 극한 = {sp.limit(v,X,int(target),dir=side)}"
        left,right = [sp.limit(v,X,int(target),dir=k) for k in ("-","+")]
        return f"극한 = {left}" if left==right else f"양쪽 극한 불일치 · 좌 {left}, 우 {right}"

    if s.count("=")!=1 or "/" in s:
        raise ValueError
    left,right = [read(part) for part in s.split("=")]
    v = left-right
    if X not in v.free_symbols:
        raise ValueError
    if v.has(sp.Abs) and v.free_symbols=={X}:
        result = sp.solveset(v,X,domain=sp.S.Reals)
        if result==sp.EmptySet:
            return "실근 없음"
        if not isinstance(result,sp.FiniteSet) or not all(sp.simplify(v.subs(X,r))==0 for r in result):
            raise ValueError
        return f"실근 집합 = {result}  [대입 일치]"
    if v.free_symbols!={X} and v.is_polynomial(X) and sp.degree(v,X)<=4:
        poly = sp.Poly(v,X)
        if poly.degree()==1:
            a,b = poly.all_coeffs()
            if not a.free_symbols:
                return f"x = {sp.cancel(-b/a)}"
            return (f"{a} ≠ 0일 때 x = {sp.cancel(-b/a)}"
                    f"\n{a} = 0일 때 {b} = 0이면 모든 실수, 아니면 해 없음")
        result = f"매개변수 다항식 = {sp.factor(v)}\n도함수 = {sp.diff(v,X)}"
        if poly.degree()==2:
            result += f"\n판별식 = {sp.discriminant(v,X)}  (이차항 계수 ≠ 0)"
        return result
    raise ValueError
