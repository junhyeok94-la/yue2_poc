"""Freeze participants and their line assignments against one specific recording."""
import json
import math
import re

ROLES = ("피처링", "듀엣", "랩", "코러스")
INTERVALS = (0, -12, -5, -4, -3, 3, 4, 7, 12)


def lines(lyrics):
    # Raw indices distinguish identical words, repeated choruses and blank lines.
    part = ""
    result = []
    for i, text in enumerate(lyrics.split("\n")):
        text = text.strip()
        if re.fullmatch(r"\[[^]\n]*\]", text):
            part = text[1:-1]
        elif text:
            result.append(dict(line=i, text=text, section=part))
    return result


def check(ok, message="참여 가수와 파트를 확인해 주세요."):
    if not ok:
        raise ValueError(message)


def number(v, low, high):
    return type(v) in (int, float) and math.isfinite(v) and low <= v <= high


def freeze(db, plan, source, seconds, models, versions):
    check(isinstance(plan, dict))
    members, rows = plan.get("singers"), plan.get("lines")
    check(isinstance(members, list) and 2 <= len(members) <= 8, "가수를 2~8명 선택해 주세요.")
    singers = []
    used, voices = set(), set()
    prior = source.get("ensemble", {}).get("singers", [])
    for i, m in enumerate(members):
        check(isinstance(m, dict))
        artist, voice = m.get("artistId"), m.get("voice")
        check(isinstance(artist,str) and isinstance(voice,str) and voice in models,
              "사용 가능한 목소리를 선택해 주세요.")
        check(artist not in used and voice not in voices, "같은 가수나 목소리는 한 번만 배정할 수 있어요.")
        used.add(artist)
        voices.add(voice)
        pinned = next((s for s in prior if (s["artistId"],s["voice"]) == (artist,voice)),None)
        record = db.execute("SELECT body FROM docs WHERE kind='artist' AND id=?",(artist,)).fetchone()
        profile = json.loads(record["body"]) if record else {}
        if pinned:
            name = pinned["name"]
        elif i == 0 and source.get("artistId") == artist and source.get("voice") == voice:
            name = source.get("artist") or profile.get("title")
        else:
            check(profile.get("voice") == voice and not profile.get("hidden"),
                  "가수의 목소리가 바뀌었어요. 새로고침 후 다시 배정해 주세요.")
            name = profile["title"]
        if i == 0 and source.get("voice"):
            check(voice == source["voice"], "원곡에 고정한 메인 가수를 유지해 주세요.")
        role = m.get("role","피처링") if i else "메인"
        gain, shift = m.get("gain",0), m.get("shift",0) if i else 0
        check(name and (not i or role in ROLES) and number(gain,-12,6)
              and type(shift) is int and shift in INTERVALS)
        version = models[voice].get("version",1) if isinstance(models[voice],dict) else 1
        singers.append(dict(artistId=artist,name=name,voice=voice,version=version,
                            voiceVersion=versions.get(voice,voice),role=role,gain=gain,shift=shift))
    lyrics = lines(source["lyrics"])
    check(lyrics and isinstance(rows,list) and len(rows)==len(lyrics),"원곡 가사와 배정한 줄이 달라요.")
    assigned = set()
    previous = -1
    for line,row in zip(lyrics,rows):
        check(isinstance(row,dict) and row.get("line")==line["line"])
        if row.get("skip") is True:
            line.update(skip=True,parts=[])
            continue
        parts = row.get("parts",[])
        check(isinstance(parts,list) and all(type(n) is int and 0<=n<len(singers) for n in parts)
              and len(parts)==len(set(parts)))
        parts = sorted(parts) or [0]
        assigned.update(parts)
        line["parts"]=parts
        t = row.get("start")
        if t is not None:
            check(number(t,0,seconds-.04) and t-previous>=.04-1e-6,
                  "시작 시점을 곡 길이 안에서 가사 순서대로 적어 주세요.")
            line["start"]=t
            previous=t
    check(assigned==set(range(len(singers))),"모든 참여 가수에게 한 줄 이상 배정해 주세요.")
    return dict(singers=singers,lines=lyrics)
