"""사진에서 추출한 텍스트를 기준으로 풀이 경로 선택."""
import re

KOREAN = re.compile(r"갈래|화자|윗글|보기.{0,6}바탕|지문|서술자|밑줄|시어|맞춤법|표현상|문법|작품|다음 글")
MATH = re.compile(r"방정식|\|[^|\n]+\|\s*=|[fgh]['′]\(|d/dx|함수|미분|극한|적분|수열|부등식|확률|삼각형|실근|근의 합|절댓값|"
                  r"\\(?:lim|int|sum|frac|sqrt|dfrac|cdot|leq|geq)|[a-zA-Z0-9)]\s*(?:=|＝|\^|²|³|[+\-−×÷*/]\s*[a-z0-9])")


def classify(text):
    math, korean = bool(MATH.search(text)), bool(KOREAN.search(text))
    if math and korean:
        return "혼합"
    if math:
        return "수학"
    return "국어" if korean else "일반"
