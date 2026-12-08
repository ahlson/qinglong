#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青龙面板用：每天给一个人或多人各推一条「人生日报」。

一个环境变量搞定档案 + 天气配置，三种写法都支持：

1) 单人（原来的写法）：
  LIFECOUNTER_PROFILE={"nickname":"小宋","gender":"男","lunar_birthday":"2002/12/08","region":"河南省郑州市中原区","qweather_host":"xxxx.qweatherapi.com","qweather_key":"xxx","lat":34.75,"lon":113.63}

2) 多人（每人各带自己的天气配置）：
  LIFECOUNTER_PROFILE=[{...小宋...},{...另一个人...}]

3) 多人共享一套和风天气 Key（推荐，不用重复写 host/key）：
  LIFECOUNTER_PROFILE={"qweather_host":"xxxx.qweatherapi.com","qweather_key":"xxx",
    "profiles":[
      {"nickname":"小宋","gender":"男","lunar_birthday":"2002/12/08","region":"河南省郑州市中原区","lat":34.75,"lon":113.63},
      {"nickname":"阿明","gender":"男","lunar_birthday":"1998/03/12","region":"北京市海淀区","lat":39.98,"lon":116.31}
    ]}

本地只做一件事：把农历生日换算成公历，算出今天是你来到世界的第几天。
天气由和风天气 API 取原始数据直接喂给 AI；节日、关心点、语气、天数怎么说全交给 AI 判断。
运行时刻也传给 AI，早上/晚上/深夜由 AI 结合天气和日子自然说出来。
推送复用仓库里的 notify.py（notify.send），脚本里不写任何推送地址。

青龙环境变量：
  LIFECOUNTER_PROFILE  必填，上面任一写法
  AI_API_KEY           大模型 API Key（必填，否则只发备用短句）
  AI_API_BASE          接口地址，默认 https://api.openai.com/v1
  AI_MODEL             模型名，默认 gpt-4o-mini
  AI_TIMEOUT           AI 超时秒数，默认 20
  DRY_RUN              设为 1 时只打印不推送（本地调试用）

和风天气：免费注册 https://console.qweather.com ，建项目后拿 API Host 和 API Key。
  经纬度可直接从地图取，郑州中原区约 lat=34.75 lon=113.63。

cron 示例： 5 0 * * * python3 /ql/data/scripts/LifeCounter.py
"""

import json
import os
import re
from datetime import date, datetime, timedelta


REQUIRED = ("nickname", "gender", "lunar_birthday", "region")
WX_KEYS = ("qweather_host", "qweather_key", "lat", "lon")


# ---------- 配置：一个 JSON 环境变量，支持单人 / 多人 ----------
def _load_profiles():
    raw = os.getenv("LIFECOUNTER_PROFILE", "").strip()
    if not raw:
        raise RuntimeError("缺少青龙环境变量 LIFECOUNTER_PROFILE，示例见脚本顶部注释")
    try:
        data = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"LIFECOUNTER_PROFILE 不是合法 JSON：{exc}") from exc

    shared = {}
    if isinstance(data, dict) and isinstance(data.get("profiles"), list):
        people = data["profiles"]
        shared = {k: data.get(k, "") for k in WX_KEYS}
    elif isinstance(data, dict):
        people = [data]
    elif isinstance(data, list):
        people = data
    else:
        raise RuntimeError("LIFECOUNTER_PROFILE 必须是对象或对象数组")

    if not people:
        raise RuntimeError("LIFECOUNTER_PROFILE 里没有任何人")

    result = []
    for i, person in enumerate(people, 1):
        if not isinstance(person, dict):
            raise RuntimeError(f"LIFECOUNTER_PROFILE 第 {i} 项不是对象")
        missing = [k for k in REQUIRED if not str(person.get(k, "")).strip()]
        if missing:
            raise RuntimeError(f"LIFECOUNTER_PROFILE 第 {i} 个人缺少字段：" + ", ".join(missing))
        item = dict(person)
        # 顶层共享天气配置兜底；再兜底到独立环境变量
        for k in WX_KEYS:
            if not str(item.get(k, "")).strip():
                item[k] = shared.get(k, "") or os.getenv("QWEATHER_" + k.upper(), "")
        result.append(item)
    return result


PROFILES = _load_profiles()

import requests
import notify


# ---------- 农历换算表（1900-2100，仅 201 个整数，无需装库） ----------
# 这张表就是把农历生日换算成公历用的——没有它就算不出"第几天"。
LUNAR_INFO = (
    0x4bd8,0x4ae0,0xa570,0x54d5,0xd260,0xd950,0x16554,0x56a0,0x9ad0,0x55d2,
    0x4ae0,0xa5b6,0xa4d0,0xd250,0x1d255,0xb540,0xd6a0,0xada2,0x95b0,0x14977,
    0x4970,0xa4b0,0xb4b5,0x6a50,0x6d40,0x1ab54,0x2b60,0x9570,0x52f2,0x4970,
    0x6566,0xd4a0,0xea50,0x16a95,0x5ad0,0x2b60,0x186e3,0x92e0,0x1c8d7,0xc950,
    0xd4a0,0x1d8a6,0xb550,0x56a0,0x1a5b4,0x25d0,0x92d0,0xd2b2,0xa950,0xb557,
    0x6ca0,0xb550,0x15355,0x4da0,0xa5b0,0x14573,0x52b0,0xa9a8,0xe950,0x6aa0,
    0xaea6,0xab50,0x4b60,0xaae4,0xa570,0x5260,0xf263,0xd950,0x5b57,0x56a0,
    0x96d0,0x4dd5,0x4ad0,0xa4d0,0xd4d4,0xd250,0xd558,0xb540,0xb6a0,0x195a6,
    0x95b0,0x49b0,0xa974,0xa4b0,0xb27a,0x6a50,0x6d40,0xaf46,0xab60,0x9570,
    0x4af5,0x4970,0x64b0,0x74a3,0xea50,0x6b58,0x5ac0,0xab60,0x96d5,0x92e0,
    0xc960,0xd954,0xd4a0,0xda50,0x7552,0x56a0,0xabb7,0x25d0,0x92d0,0xcab5,
    0xa950,0xb4a0,0xbaa4,0xad50,0x55d9,0x4ba0,0xa5b0,0x15176,0x52b0,0xa930,
    0x7954,0x6aa0,0xad50,0x5b52,0x4b60,0xa6e6,0xa4e0,0xd260,0xea65,0xd530,
    0x5aa0,0x76a3,0x96d0,0x4afb,0x4ad0,0xa4d0,0x1d0b6,0xd250,0xd520,0xdd45,
    0xb5a0,0x56d0,0x55b2,0x49b0,0xa577,0xa4b0,0xaa50,0x1b255,0x6d20,0xada0,
    0x14b63,0x9370,0x49f8,0x4970,0x64b0,0x168a6,0xea50,0x6b20,0x1a6c4,0xaae0,
    0x92e0,0xd2e3,0xc960,0xd557,0xd4a0,0xda50,0x5d55,0x56a0,0xa6d0,0x55d4,
    0x52d0,0xa9b8,0xa950,0xb4a0,0xb6a6,0xad50,0x55a0,0xaba4,0xa5b0,0x52b0,
    0xb273,0x6930,0x7337,0x6aa0,0xad50,0x14b55,0x4b60,0xa570,0x54e4,0xd160,
    0xe968,0xd520,0xdaa0,0x16aa6,0x56d0,0x4ae0,0xa9d4,0xa2d0,0xd150,0xf252,
    0xd520,
)
LUNAR_BASE = date(1900, 1, 31)
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
MONTH_NAMES = ("正月", "二月", "三月", "四月", "五月", "六月",
               "七月", "八月", "九月", "十月", "十一月", "十二月")
DAY_NAMES = ("初一","初二","初三","初四","初五","初六","初七","初八","初九","初十",
             "十一","十二","十三","十四","十五","十六","十七","十八","十九","二十",
             "廿一","廿二","廿三","廿四","廿五","廿六","廿七","廿八","廿九","三十")


def _leap_month(y):
    return LUNAR_INFO[y - 1900] & 0xF


def _leap_days(y):
    return 30 if LUNAR_INFO[y - 1900] & 0x10000 else 29


def _month_days(y, m):
    return 30 if LUNAR_INFO[y - 1900] & (0x8000 >> (m - 1)) else 29


def _year_days(y):
    total = 348 + sum(1 for m in range(1, 13) if _month_days(y, m) == 30)
    return total + (_leap_days(y) if _leap_month(y) else 0)


def lunar_to_solar(year, month, day, leap=False):
    if not (1900 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 30):
        raise ValueError(f"农历日期超出范围：{year}/{month}/{day}")
    if leap and _leap_month(year) != month:
        raise ValueError(f"{year} 年农历{month}月不是闰月")
    if day > (_leap_days(year) if leap else _month_days(year, month)):
        raise ValueError(f"{year} 年农历{month}月没有 {day} 日")
    offset = sum(_year_days(y) for y in range(1900, year))
    for m in range(1, month):
        offset += _month_days(year, m)
        if _leap_month(year) == m:
            offset += _leap_days(year)
    if leap:
        offset += _month_days(year, month)
    return LUNAR_BASE + timedelta(days=offset + day - 1)


def solar_to_lunar(day):
    if day < LUNAR_BASE or day.year > 2100:
        raise ValueError("日期超出农历表范围（1900-2100）")
    offset = (day - LUNAR_BASE).days
    year = 1900
    while True:
        yd = _year_days(year)
        if offset < yd:
            break
        offset -= yd
        year += 1
    leap = _leap_month(year)
    for m in range(1, 13):
        md = _month_days(year, m)
        if offset < md:
            return year, m, offset + 1, False
        offset -= md
        if leap == m:
            ld = _leap_days(year)
            if offset < ld:
                return year, m, offset + 1, True
            offset -= ld
    raise ValueError("农历换算失败")


def lunar_text(year, month, day, leap=False):
    return f"{'闰' if leap else ''}{MONTH_NAMES[month - 1]}{DAY_NAMES[day - 1]}"


# ---------- 本地唯一的"逻辑"：农历生日 -> 今天第几天 ----------
def build_stats(today, profile):
    value = str(profile["lunar_birthday"]).strip()
    m = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})(闰)?", value)
    if not m:
        raise ValueError("农历生日格式应为 2002/12/08（闰月可加“闰”字）")
    by, bm, bd, bleap = int(m.group(1)), int(m.group(2)), int(m.group(3)), bool(m.group(4))
    birth = lunar_to_solar(by, bm, bd, bleap)
    life_days = (today - birth).days + 1
    if life_days < 1:
        raise ValueError("出生日期晚于今天")
    ly, lm, ld, _ = solar_to_lunar(today)
    countdown = None
    for year in (ly, ly + 1):
        candidates = []
        if _leap_month(year) == bm:
            try:
                candidates.append(lunar_to_solar(year, bm, bd, True))
            except ValueError:
                pass
        if not bleap:
            try:
                candidates.append(lunar_to_solar(year, bm, bd, False))
            except ValueError:
                pass
        for cand in sorted(candidates):
            if cand >= today:
                countdown = (cand - today).days
                break
        if countdown is not None:
            break
    age = today.year - birth.year
    if (today.month, today.day) < (birth.month, birth.day):
        age -= 1
    return {
        "life_days": life_days,
        "lunar_today": lunar_text(ly, lm, ld),
        "birthday_countdown": countdown,
        "age": age,
        "next_birthday_age": age + 1 if countdown else age,
    }


# ---------- 时刻：早中晚由 AI 结合环境自己说，不写死 ----------
def _time_desc(hour):
    if hour < 5:
        return "凌晨"
    if hour < 8:
        return "清晨"
    if hour < 11:
        return "早上"
    if hour < 13:
        return "中午"
    if hour < 17:
        return "下午"
    if hour < 19:
        return "傍晚"
    if hour < 23:
        return "晚上"
    return "深夜"


def _fallback_greeting(hour):
    if 5 <= hour < 11:
        return "早上好"
    if 11 <= hour < 13:
        return "中午好"
    if 13 <= hour < 18:
        return "下午好"
    if 18 <= hour < 23:
        return "晚上好"
    return "夜安"


# ---------- 和风天气：坐标直查，一次拿全，不做地理编码 ----------
COMPASS = {"n":"北", "nne":"东北偏北", "ne":"东北", "ene":"东北偏东", "e":"东",
           "ese":"东南偏东", "se":"东南", "sse":"东南偏南", "s":"南", "ssw":"西南偏南",
           "sw":"西南", "wsw":"西南偏西", "w":"西", "wnw":"西北偏西", "nw":"西北",
           "nnw":"西北偏北"}
PRECIP = {"rain":"雨", "snow":"雪", "ice":"冰粒或冻雨", "mixed":"雨夹雪",
          "none":"无", "unknown":"未知"}


def _num(obj, key, suffix=""):
    v = (obj or {}).get(key)
    if isinstance(v, dict):
        v = v.get("value")
    return f"{v}{suffix}" if v is not None else "未知"


def _qw_get(host, path, headers, params=None, timeout=6):
    if not host.startswith("http"):
        host = "https://" + host
    r = requests.get(host.rstrip("/") + path, headers=headers,
                     params=params or {}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _norm_coords(lat, lon, nickname):
    """经纬度写反时自动纠正并提醒；中国境内纬度约 18~54、经度约 73~135。"""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        raise ValueError(f"经纬度必须是数字：lat={lat}, lon={lon}")
    if abs(la) > 60 and abs(lo) < 60:
        print(f"[{nickname}] 注意：经纬度写反了（lat={la} 是经度，lon={lo} 是纬度），"
              f"已自动按 lat={lo}, lon={la} 查询，请尽快修正配置。")
        la, lo = lo, la
    return f"{la:.2f}", f"{lo:.2f}"


def get_weather(profile):
    """返回给 AI 的天气原文字符串；没配或失败返回空串。"""
    host = str(profile.get("qweather_host", "")).strip()
    key = str(profile.get("qweather_key", "")).strip()
    lat = str(profile.get("lat", "")).strip()
    lon = str(profile.get("lon", "")).strip()
    if not all((host, key, lat, lon)):
        print(f"[{profile['nickname']}] 未配置天气字段，本次无天气数据")
        return ""
    lat, lon = _norm_coords(lat, lon, str(profile["nickname"]).strip())
    headers = {"X-QW-Api-Key": key}
    base = f"/weather/v1/{{api}}/{lat}/{lon}"
    blocks = []
    try:
        cur = _qw_get(host, base.format(api="current"), headers, {"lang": "zh"})
        condition = cur.get("condition", {})
        wind = cur.get("wind", {})
        precip = cur.get("precipitation", {})
        lines = [
            f"观测时间：{cur.get('validTime', '')}",
            f"当前天气：{condition.get('text', '未知')}",
            f"当前温度：{_num(cur, 'temperature', '°C')}",
            f"体感温度：{_num(cur, 'feelsLike', '°C')}",
            f"相对湿度：{round((cur.get('humidity') or 0) * 100)}%",
            f"风向：{COMPASS.get((wind.get('direction') or {}).get('compass'), '未知')}，"
            f"风速：{_num(wind.get('speed'), 'value', ' m/s')}，蒲福风级：{wind.get('scale', '未知')}",
            f"阵风：{_num(cur.get('windGust'), 'value', ' m/s')}",
            f"降水类型：{PRECIP.get(precip.get('type'), '未知')}，"
            f"降水量：{_num(precip.get('amount'), 'value', ' mm')}，"
            f"降水强度：{_num(precip.get('intensity'), 'value', ' mm/h')}",
            f"气压：{_num(cur, 'pressure', ' hPa')}，能见度：{_num(cur, 'visibility', ' m')}",
            f"紫外线指数：{cur.get('uvIndex', '未知')}",
        ]
        blocks.append("【实时天气】\n" + "\n".join(lines))
    except Exception as exc:
        print(f"[{profile['nickname']}] 实时天气获取失败：{exc}")

    try:
        data = _qw_get(host, base.format(api="daily"), headers,
                       {"days": 1, "lang": "zh", "localTime": "true"})
        day = (data.get("days") or [None])[0] or {}
        dt = day.get("daytime") or {}
        nt = day.get("nighttime") or {}
        astro = day.get("astro") or {}
        lines = [
            f"白天天气：{(dt.get('condition') or {}).get('text', '未知')}，"
            f"夜间天气：{(nt.get('condition') or {}).get('text', '未知')}",
            f"今日最高温：{_num(day, 'temperatureMax', '°C')}，"
            f"今日最低温：{_num(day, 'temperatureMin', '°C')}",
            f"白天降水概率：{round((dt.get('precipitation') or {}).get('probability', 0) * 100)}%，"
            f"夜间降水概率：{round((nt.get('precipitation') or {}).get('probability', 0) * 100)}%",
            f"白天降水类型：{PRECIP.get((dt.get('precipitation') or {}).get('type'), '未知')}，"
            f"夜间降水类型：{PRECIP.get((nt.get('precipitation') or {}).get('type'), '未知')}",
            f"白天风速：{_num(dt.get('wind'), 'speed', ' m/s')}，白天阵风：{_num(dt.get('windGustMax'), 'value', ' m/s')}",
            f"紫外线最大值：{day.get('uvIndexMax', '未知')}",
            f"日出：{astro.get('sunrise', '未知')}，日落：{astro.get('sunset', '未知')}",
        ]
        blocks.append("【今日预报】\n" + "\n".join(lines))
    except Exception as exc:
        print(f"[{profile['nickname']}] 每日天气获取失败：{exc}")

    try:
        alerts = _qw_get(host, f"/weatheralert/v1/current/{lat}/{lon}",
                         headers, {"lang": "zh"})
        items = alerts.get("alerts") or []
        if items:
            texts = []
            for a in items:
                if isinstance(a, dict):
                    # 只留标题和正文，去掉 severity/typeName/sender 这类机器字段，
                    # 免得 AI 把“中等”“黄色”等等级词直接搬进正文
                    parts = [str(a[k]) for k in ("title", "text") if a.get(k)]
                    if parts:
                        texts.append(" / ".join(dict.fromkeys(parts)))
            if texts:
                blocks.append("【天气预警】\n" + "\n".join(f"- {t}" for t in texts))
    except Exception as exc:
        print(f"[{profile['nickname']}] 天气预警获取失败：{exc}")

    return "\n".join(blocks)


# ---------- 正文：全部交给 AI，失败只发短句 ----------
def ai_prompt(ctx):
    nickname = ctx["nickname"]
    days = ctx["birthday_countdown"]
    if days == 0:
        birthday_rule = (
            f"今天是农历生日，满 {ctx['next_birthday_age']} 岁。"
            f"必须自然地祝一句“{nickname}，{ctx['next_birthday_age']}岁生日快乐”"
        )
    elif days is not None and days < 30:
        birthday_rule = (
            f"距离农历生日还有 {days} 天，到时满 {ctx['next_birthday_age']} 岁。"
            "可以自然提一句生日快到了，不必每天提"
        )
    else:
        birthday_rule = (
            f"距离农历生日：{days if days is not None else '未知'} 天。"
            "不要提生日，全文不要出现“生日”两个字"
        )
    weather_text = ctx["weather"] or "（今天没有拿到天气数据）"

    # 生日信息只按当天情况说一次，不重复强调、不在禁提时反复出现“生日”二字
    if days == 0:
        bday_line = f"今天是他生日，满 {ctx['next_birthday_age']} 岁，要自然祝一句生日快乐。"
    elif days is not None and days < 30:
        bday_line = f"再过 {days} 天就是他的生日，满 {ctx['next_birthday_age']} 岁，今天可以先不提。"
    else:
        bday_line = "按你掌握的情况，今天没有需要特别庆祝的日子。"

    # 用日期确定当天文风，避免 AI 每天不自觉用同一种说法
    styles = (
        "家常口语，怎么说顺口怎么来",
        "带点科技感，像系统在报一条运行记录",
        "古风一点，像旧时朋友的手札",
        "未来感，像从很远的地方发来的讯息",
        "安静文艺，句子短一点",
        "俏皮一点，可以开个小玩笑",
    )
    day_index = ctx["today"].toordinal() if "today" in ctx else 0
    style = styles[day_index % len(styles)]

    return f"""以{nickname}朋友的身份，写一条发给他的日常问候。你现在的时间是{ctx['time_str']}（{ctx['time_desc']}）。

写什么：先像朋友那样自然开口（用符合{ctx['time_desc']}的打招呼方式），再顺着今天的天气或日子聊两句贴切的关心，中间自然带一句他来到这世上已经 {ctx['life_days']} 天（数字照抄）。今天的语气风格：{style}。整段 120 字以内，写完收住，用句号或感叹号结尾。

他那边的情况：
- 今天 {ctx['date_str']}，{ctx['weekday']}，农历{ctx['lunar_today']}，在{ctx['region']}。
- {bday_line}
- 下面给的是天气观测数据，只有你能看到，他是看不到的。

{weather_text}

把这些天气数据当成你自己知道的情况，用朋友聊天的话说出来。你在外地，没亲眼见到，只说"你那边冷/雪大/路滑，当心点"这种话就够了；说冷就直说冷，零下十几度路面结冰是明摆着的，别用"可能"。有异常天气提醒时，把它变成你的一句叮嘱，不要念出提醒的名称或等级。只挑最要紧的一两点聊透，不要把温度、风、雪、雾挨个报一遍。数据里没写的事不要编。

只输出这一段正文本身。不要标题、标签、列表、引号、表情、解释。"""


def _check_content(text, ctx):
    if not text:
        return False, "空正文"
    reasons = []
    if text[-1] not in "。！？!?…~":
        reasons.append("没有正常结尾")
    if len(text) > 180:
        reasons.append("正文过长")
    if re.match(r"^(天气|提醒|标题)[:：]", text):
        reasons.append("输出了标签")
    if str(ctx["life_days"]) not in text:
        reasons.append("正文缺少天数数字")
    # 机器字段/等级词不许出现在正文里（提示词里已不再示范这些词，这里只做兜底）
    bot_terms = ("体感温度", "能见度", "降水概率", "紫外线指数", "天气预警",
                 "预警等级", "黄色预警", "橙色预警", "红色预警", "蓝色预警", "中等预警")
    hits = [w for w in bot_terms if w in text]
    if hits:
        reasons.append("出现机器/等级词：" + "/".join(hits))
    days = ctx["birthday_countdown"]
    if days is not None and days >= 30 and "生日" in text:
        reasons.append("错误地提了生日")
    if days == 0 and ("生日" not in text or str(ctx["next_birthday_age"]) not in text):
        reasons.append("生日祝福缺少正确岁数")
    return (not reasons), "、".join(reasons)


def _extract_text(choice):
    """稳妥取正文：兼容 content 为 None/list，以及推理模型放在 reasoning_content 的情况。"""
    msg = choice.get("message") or {}
    content = msg.get("content")
    if content is None:
        content = msg.get("reasoning_content")
    if isinstance(content, list):
        content = "".join(
            c.get("text", "") for c in content
            if isinstance(c, dict) and c.get("type") in (None, "text")
        )
    return content.strip() if isinstance(content, str) else ""


def generate_content(ctx):
    base = os.getenv("AI_API_BASE") or os.getenv("LC_AI_BASE") or "https://api.openai.com/v1"
    key = os.getenv("AI_API_KEY") or os.getenv("LC_AI_KEY") or ""
    model = os.getenv("AI_MODEL") or os.getenv("LC_AI_MODEL") or "gpt-4o-mini"
    try:
        timeout = int(os.getenv("AI_TIMEOUT", "20"))
    except ValueError:
        timeout = 20
    try:
        retries = max(0, min(5, int(os.getenv("AI_RETRIES", "2"))))
    except ValueError:
        retries = 2
    max_attempts = retries + 1
    if not key:
        print("未配置 AI_API_KEY，本次只发备用短句")
        return None

    prompt = ai_prompt(ctx)
    for attempt in range(max_attempts):
        last = attempt == max_attempts - 1
        try:
            r = requests.post(
                base.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.8 if attempt == 0 else 0.4,
                    "max_tokens": 800,
                },
                timeout=timeout,
            )
            r.raise_for_status()
            choice = r.json()["choices"][0]
            finish = choice.get("finish_reason") or ""
            text = _extract_text(choice)
            text = re.sub(r"^```(?:text)?|```$", "", text).strip().strip('"').strip()
            ok, reason = _check_content(text, ctx)
            if finish == "length":
                ok, reason = False, "输出被截断"
            if ok:
                return text
            if last:
                print(f"[{ctx['nickname']}] AI 连续 {max_attempts} 次正文不合格（{reason}），本次只发备用短句")
                return None
            print(f"[{ctx['nickname']}] AI 正文不合格（{reason}），重试 {attempt + 1}/{retries}")
            days = ctx["birthday_countdown"]
            if days is not None and days >= 30:
                rule = f"今天距离生日还有 {days} 天，全文禁止出现“生日”两个字。"
            elif days == 0:
                rule = f"今天是生日，必须写“{ctx['nickname']}，{ctx['next_birthday_age']}岁生日快乐”。"
            else:
                rule = "生日按上面的硬性规则处理。"
            prompt = (ai_prompt(ctx)
                      + f"\n\n【上次生成不合格：{reason}】请重写：写完整句子、正常结尾、120 字以内，"
                      + f"正文必须出现数字 {ctx['life_days']}。{rule}")
        except requests.Timeout:
            if last:
                print(f"[{ctx['nickname']}] AI 生成超时（>{timeout}s），本次只发备用短句")
                return None
            print(f"[{ctx['nickname']}] AI 生成超时（>{timeout}s），重试 {attempt + 1}/{retries}")
            timeout = max(5, timeout // 2)  # 超时后缩短等待，避免整轮拖太久
        except requests.HTTPError as exc:
            status = getattr(exc.response, "status_code", 0)
            if status in (401, 403, 404, 429):
                print(f"[{ctx['nickname']}] AI 接口返回 {status}（配置/额度问题），不重试，只发备用短句")
                return None
            if last:
                print(f"[{ctx['nickname']}] AI 接口异常（{exc}），本次只发备用短句")
                return None
            print(f"[{ctx['nickname']}] AI 接口异常（{exc}），重试 {attempt + 1}/{retries}")
        except Exception as exc:
            if last:
                print(f"[{ctx['nickname']}] AI 生成失败（{exc}），本次只发备用短句")
                return None
            print(f"[{ctx['nickname']}] AI 生成失败（{exc}），重试 {attempt + 1}/{retries}")
    print(f"[{ctx['nickname']}] AI 连续 {max_attempts} 次未生成合格正文，本次只发备用短句")
    return None


def main():
    now = datetime.now()
    today = now.date()
    weather_cache = {}
    for person in PROFILES:
        nickname = str(person["nickname"]).strip()
        try:
            stats = build_stats(today, person)
        except Exception as exc:
            print(f"[{nickname}] 档案计算失败：{exc}，跳过")
            continue

        wx_key = tuple(str(person.get(k, "")).strip() for k in WX_KEYS)
        if wx_key not in weather_cache:
            weather_cache[wx_key] = get_weather(person)
        weather = weather_cache[wx_key]

        ctx = {
            "nickname": nickname,
            "today": today,
            "date_str": f"{now.year}年{now.month}月{now.day}日",
            "time_str": now.strftime("%Y年%m月%d日 %H:%M"),
            "time_desc": _time_desc(now.hour),
            "weekday": WEEKDAYS[now.weekday()],
            "region": str(person["region"]).strip(),
            "lunar_today": stats["lunar_today"],
            "life_days": stats["life_days"],
            "age": stats["age"],
            "birthday_countdown": stats["birthday_countdown"],
            "next_birthday_age": stats["next_birthday_age"],
            "weather": weather,
        }
        content = generate_content(ctx)
        if not content:
            content = f"{nickname}，第{stats['life_days']}个{_fallback_greeting(now.hour)}"
        title = f"「人生日报」{nickname}"
        print(title)
        print(content)
        if os.getenv("DRY_RUN") == "1":
            print("DRY_RUN=1，未推送")
            continue
        try:
            notify.send(title, content)
        except Exception as exc:
            print(f"[{nickname}] 推送失败：{exc}")


if __name__ == "__main__":
    main()
