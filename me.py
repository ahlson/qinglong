
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
LifeCounter V2.0
青龙 2.24.0 每日人生计时器

功能：
1. 每日人生天数、周数、小时数
2. 公历、农历、星期
3. 农历生日倒计时及独立祝福推送
4. 10000 / 11000 / 12000 天里程碑
5. 天气及穿衣建议
6. 大风、暴雪、寒潮风险提醒
7. 80岁人生进度条
8. 年度、月度、周进度
9. 哲学、励志、生活随机语录
10. Bark JSON POST 推送

依赖：lunar-python
"""

import os
import sys
import json
import random
import calendar
import urllib.request
import urllib.parse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from lunar_python import Lunar, Solar


# ==================================================
# 1. 配置
# ==================================================

# 出生日期采用农历录入
BIRTH_CALENDAR = os.getenv(
    "BIRTH_CALENDAR", "lunar"
)

BIRTH_YEAR = int(os.getenv("BIRTH_YEAR", "2001"))
BIRTH_MONTH = int(os.getenv("BIRTH_MONTH", "11"))
BIRTH_DAY = int(os.getenv("BIRTH_DAY", "12"))

BIRTH_IS_LEAP = (
    os.getenv("BIRTH_IS_LEAP", "false").lower()
    == "true"
)

# 农历转换为公历，作为人生天数计算基准
if BIRTH_CALENDAR == "lunar":

    lunar_birth = Lunar.fromYmd(
        BIRTH_YEAR,
        -BIRTH_MONTH if BIRTH_IS_LEAP else BIRTH_MONTH,
        BIRTH_DAY
    )

    solar_birth = lunar_birth.getSolar()

    BIRTH_DATE = date(
        solar_birth.getYear(),
        solar_birth.getMonth(),
        solar_birth.getDay()
    )

else:
    BIRTH_DATE = date(
        BIRTH_YEAR,
        BIRTH_MONTH,
        BIRTH_DAY
    )

WEATHER_CITY = os.getenv(
    "WEATHER_CITY", ""
)

WEATHER_LAT = float(
    os.getenv("WEATHER_LAT", "")
)

WEATHER_LON = float(
    os.getenv("WEATHER_LON", "")
)

TIMEZONE = os.getenv(
    "TIMEZONE", "Asia/Shanghai"
)

BARK_KEY = os.getenv("BARK_KEY", "").strip()

BARK_SERVER = os.getenv(
    "BARK_SERVER", "https://api.day.app"
).rstrip("/")

BARK_GROUP = os.getenv(
    "BARK_GROUP", "人生计时器"
)

BARK_ICON = os.getenv("BARK_ICON", "").strip()

LIFE_EXPECTANCY = 80

MILESTONES = [10000, 11000, 12000]

TIMEOUT = 20


# ==================================================
# 2. 语录库
# ==================================================

QUOTES = {
    "哲学": [
        "未经审视的人生不值得过。",
        "我们无法改变过去，但可以决定如何面对今天。",
        "真正的自由，是能够选择自己想过的生活。",
        "时间是生命最公平的分配，每个人每天都是24小时。",
        "人生的意义，不是找到答案，而是不断提出值得回答的问题。",
        "你无法两次踏入同一条河流。",
        "认识自己，是一切成长的开始。",
        "真正重要的东西，往往无法用金钱衡量。",
        "世界不会因为你的犹豫而停止运转。",
        "生命的长度有限，但生命的深度可以无限。"
    ],

    "励志": [
        "不要害怕走得慢，只要不停止前进。",
        "今天的努力，是明天的底气。",
        "每一个不起眼的今天，都在塑造未来的你。",
        "不要等待机会，创造机会。",
        "你已经走过很多路，未来还有更多风景。",
        "把困难当作成长的必经之路。",
        "坚持做正确的事，时间会给你答案。",
        "真正的进步，是比昨天的自己更好。",
        "慢慢来，比较快。",
        "你不需要一下子变得优秀，只需要每天进步一点。"
    ],

    "生活": [
        "好好吃饭，好好睡觉，好好生活。",
        "生活不必完美，但要认真。",
        "今天也要记得给自己一个微笑。",
        "平凡的日子，也值得认真对待。",
        "去看看世界，也别忘记欣赏身边的风景。",
        "愿你眼里有光，心中有方向。",
        "不要辜负每一个清晨，也不要辜负自己。",
        "有空的时候，多陪陪家人。",
        "生活的美好，藏在那些微小的瞬间里。",
        "今天也要保持好奇，继续探索世界。"
    ]
}


# ==================================================
# 3. 天气代码
# ==================================================

WEATHER_CODES = {
    0: "晴",
    1: "大部晴朗",
    2: "多云",
    3: "阴",
    45: "雾",
    48: "冻雾",
    51: "毛毛雨",
    53: "中等毛毛雨",
    55: "强毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "雪粒",
    80: "阵雨",
    81: "中等阵雨",
    82: "强阵雨",
    85: "阵雪",
    86: "强阵雪",
    95: "雷暴",
    96: "雷暴伴冰雹",
    99: "强雷暴伴冰雹"
}

RAIN_CODES = {
    51, 53, 55, 56, 57,
    61, 63, 65, 66, 67,
    80, 81, 82
}

SNOW_CODES = {
    71, 73, 75, 77, 85, 86
}

WEEKDAYS = [
    "星期一", "星期二", "星期三",
    "星期四", "星期五", "星期六", "星期日"
]


# ==================================================
# 4. 通用工具
# ==================================================

def now():
    return datetime.now(ZoneInfo(TIMEZONE))


def request_json(url, method="GET", payload=None):

    data = None
    headers = {
        "User-Agent": "LifeCounter/2.0",
        "Accept": "application/json"
    }

    if payload is not None:
        data = json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8")

        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method
    )

    with urllib.request.urlopen(
        req, timeout=TIMEOUT
    ) as response:

        return json.loads(
            response.read().decode("utf-8")
        )


def solar_date(lunar_year, lunar_month, lunar_day):

    lunar = Lunar.fromYmd(
        lunar_year, lunar_month, lunar_day
    )

    solar = lunar.getSolar()

    return date(
        solar.getYear(),
        solar.getMonth(),
        solar.getDay()
    )


def format_date(d):

    return d.strftime("%Y年%m月%d日")


def percentage(value):

    return f"{value:.2f}%"


# ==================================================
# 5. 农历信息
# ==================================================

def get_lunar_info(today):

    lunar = Solar.fromYmd(
        today.year, today.month, today.day
    ).getLunar()

    return (
        f"农历{lunar.getYearInGanZhi()}年"
        f"{lunar.getMonthInChinese()}月"
        f"{lunar.getDayInChinese()}"
    )


# ==================================================
# 6. 农历生日
# ==================================================

def get_birthday_info(today):

    current_lunar = Solar.fromYmd(
        today.year, today.month, today.day
    ).getLunar()

    lunar_year = current_lunar.getYear()

    candidates = []

    # 多查几个农历年份，确保能找到下一个生日
    for year in range(lunar_year, lunar_year + 3):

        try:
            d = solar_date(
                year,
                BIRTH_LUNAR_MONTH,
                BIRTH_LUNAR_DAY
            )

            if d >= today:
                candidates.append(d)

        except Exception as e:
            print("农历生日转换异常：", e)

    if not candidates:
        raise RuntimeError("无法计算下一个农历生日")

    next_birthday = min(candidates)

    remaining = (next_birthday - today).days

    return {
        "date": next_birthday,
        "remaining": remaining,
        "is_birthday": remaining == 0,
        "text": (
            "🎂 今天就是你的农历生日！"
            if remaining == 0
            else f"🎂 距离农历生日还有 {remaining} 天"
        )
    }


def birthday_greeting(today, life_days):

    greetings = [
        "生日快乐！愿你往后的日子，有热爱、有期待、有自由。",
        "今天是属于你的日子。愿你身体健康，内心坚定，所行皆坦途。",
        "又长大一岁，愿你依然保持好奇，勇敢探索这个世界。",
        "愿未来的你，拥有选择生活的底气，也拥有享受生活的心情。",
        "感谢你来到这个世界。愿你一直有奔赴远方的勇气。",
        "新的一岁，愿你少些焦虑，多些快乐，越来越接近理想中的自己。",
        "愿你经历世事，仍然热爱生活；走过千山，依然心有光亮。"
    ]

    return f"""🎂 今天是你的农历生日！

农历：十一月十二
日期：{format_date(today)}

❤️ 你已经来到这个世界的第 {life_days:,} 天。

{random.choice(greetings)}

愿你平安、健康、自由。
生日快乐！"""


# ==================================================
# 7. 人生计时
# ==================================================

def get_life_info(today):

    if today < BIRTH_DATE:
        raise ValueError("出生日期不能晚于今天")

    # 出生当天计为第1天
    days = (today - BIRTH_DATE).days + 1

    weeks = days // 7

    hours = days * 24

    # 下一个80岁生日
    try:
        end_date = BIRTH_DATE.replace(
            year=BIRTH_DATE.year + LIFE_EXPECTANCY
        )
    except ValueError:
        end_date = date(
            BIRTH_DATE.year + LIFE_EXPECTANCY,
            2, 28
        )

    total_days = (end_date - BIRTH_DATE).days + 1

    progress = min(
        100,
        days / total_days * 100
    )

    remaining = max(0, total_days - days)

    # 进度条
    filled = min(
        20,
        int(progress / 5)
    )

    progress_bar = (
        "█" * filled
        + "░" * (20 - filled)
    )

    return {
        "days": days,
        "weeks": weeks,
        "hours": hours,
        "progress": progress,
        "remaining": remaining,
        "total_days": total_days,
        "progress_bar": progress_bar
    }


# ==================================================
# 8. 人生里程碑
# ==================================================

def get_milestone_info(today, life_days):

    upcoming = []

    for target in MILESTONES:

        milestone_date = (
            BIRTH_DATE + timedelta(days=target - 1)
        )

        remaining = target - life_days

        if remaining >= 0:

            upcoming.append({
                "days": target,
                "remaining": remaining,
                "date": milestone_date
            })

    # 当天触发的里程碑
    reached = [
        target
        for target in MILESTONES
        if life_days == target
    ]

    return upcoming, reached


# ==================================================
# 9. 日期进度
# ==================================================

def get_date_progress(today):

    year_days = (
        366 if calendar.isleap(today.year)
        else 365
    )

    year_day = today.timetuple().tm_yday

    month_days = calendar.monthrange(
        today.year, today.month
    )[1]

    return {
        "year_day": year_day,
        "year_days": year_days,
        "year": year_day / year_days * 100,

        "month_day": today.day,
        "month_days": month_days,
        "month": today.day / month_days * 100,

        "week": (today.weekday() + 1) / 7 * 100
    }


# ==================================================
# 10. 天气查询
# ==================================================

def get_weather(today):

    params = {
        "latitude": WEATHER_LAT,
        "longitude": WEATHER_LON,
        "timezone": TIMEZONE,
        "past_days": 1,
        "forecast_days": 3,

        "hourly": (
            "temperature_2m,"
            "weather_code,"
            "precipitation_probability,"
            "wind_speed_10m"
        ),

        "daily": (
            "weather_code,"
            "temperature_2m_max,"
            "temperature_2m_min,"
            "precipitation_probability_max,"
            "wind_speed_10m_max,"
            "wind_gusts_10m_max,"
            "snowfall_sum"
        )
    }

    url = (
        "https://api.open-meteo.com/v1/forecast?"
        + urllib.parse.urlencode(params)
    )

    data = request_json(url)

    daily = data["daily"]
    hourly = data["hourly"]

    dates = daily["time"]

    today_index = dates.index(today.isoformat())

    def value(key, index=today_index):

        v = daily[key][index]

        return 0 if v is None else v

    min_temp = value("temperature_2m_min")
    max_temp = value("temperature_2m_max")

    wind = value("wind_speed_10m_max")
    gust = value("wind_gusts_10m_max")

    snow = value("snowfall_sum")

    rain_probability = value(
        "precipitation_probability_max"
    )

    weather_codes = []

    for i, time_str in enumerate(hourly["time"]):

        hour_time = datetime.fromisoformat(time_str)

        if (
            hour_time.date() == today
            and 8 <= hour_time.hour <= 23
        ):

            code = hourly["weather_code"][i]

            if code is not None and code not in weather_codes:
                weather_codes.append(code)

    if not weather_codes:

        weather_codes = [
            value("weather_code")
        ]

    weather_labels = [
        WEATHER_CODES.get(code, "未知天气")
        for code in weather_codes
    ]

    if len(weather_labels) == 1:
        weather_text = weather_labels[0]
    else:
        weather_text = (
            weather_labels[0]
            + "转"
            + weather_labels[-1]
        )

    # 穿衣提醒
    advice = []

    if min_temp <= -20:
        advice.append("极寒天气，建议穿厚羽绒服")
    elif min_temp <= -10:
        advice.append("天气严寒，注意防寒保暖")
    elif min_temp <= 0:
        advice.append("天气寒冷，注意添加厚衣服")
    elif min_temp <= 10:
        advice.append("建议穿外套")
    elif min_temp <= 18:
        advice.append("建议适当添加衣物")
    else:
        advice.append("根据气温适当穿衣")

    if any(
        c in RAIN_CODES or c in SNOW_CODES
        for c in weather_codes
    ):
        advice.append("带好雨具，注意路面湿滑")

    if gust >= 50:
        advice.append("阵风较强，注意防风")

    if snow > 0:
        advice.append("预计有降雪，注意防滑")

    # 天气风险提醒
    alerts = []

    # 大风
    if gust >= 50:
        alerts.append(
            f"🌬️ 大风提醒：预计最大阵风 {gust:.0f} km/h，"
            "尽量避免在广告牌、树木等附近停留。"
        )

    # 暴雪风险：预报降雪量阈值
    if snow >= 5:
        alerts.append(
            f"❄️ 暴雪风险提醒：预计降雪 {snow:.1f} cm，"
            "注意道路积雪、结冰及出行安全。"
        )

    # 寒潮：与前一天最低温度比较
    yesterday_min = None

    if today_index > 0:
        yesterday_min = daily[
            "temperature_2m_min"
        ][today_index - 1]

    if (
        yesterday_min is not None
        and yesterday_min - min_temp >= 8
    ):
        alerts.append(
            f"🥶 降温提醒：最低气温较昨日下降 "
            f"{yesterday_min - min_temp:.1f}℃，注意保暖。"
        )

    elif min_temp <= -20:
        alerts.append(
            f"🥶 极寒提醒：最低气温预计达到 "
            f"{min_temp:.1f}℃，做好防寒措施。"
        )

    return {
        "weather": weather_text,
        "min": min_temp,
        "max": max_temp,
        "wind": wind,
        "gust": gust,
        "snow": snow,
        "rain": rain_probability,
        "advice": "；".join(advice),
        "alerts": alerts
    }


# ==================================================
# 11. 随机语录
# ==================================================

def get_quote():

    category = random.choice(
        list(QUOTES.keys())
    )

    content = random.choice(
        QUOTES[category]
    )

    return category, content


# ==================================================
# 12. Bark 推送
# ==================================================

def bark_push(title, body):

    if not BARK_KEY:
        raise ValueError("没有配置 BARK_KEY")

    payload = {
        "device_key": BARK_KEY,
        "title": title,
        "body": body,
        "group": BARK_GROUP,
        "isArchive": 1
    }

    if BARK_ICON:
        payload["icon"] = BARK_ICON

    url = BARK_SERVER + "/push"

    result = request_json(
        url,
        method="POST",
        payload=payload
    )

    if result.get("code") != 200:
        raise RuntimeError(
            f"Bark 推送失败：{result}"
        )

    return result


# ==================================================
# 13. 生成每日早报
# ==================================================

def build_message():

    today = now().date()

    weekday = WEEKDAYS[today.weekday()]

    lunar_text = get_lunar_info(today)

    life = get_life_info(today)

    birthday = get_birthday_info(today)

    progress = get_date_progress(today)

    upcoming, reached = get_milestone_info(
        today, life["days"]
    )

    quote_category, quote = get_quote()

    # 天气
    try:

        weather = get_weather(today)

        weather_text = f"""📍 天气：{weather['weather']}
🌡️ 温度：{weather['min']:.0f}℃ ~ {weather['max']:.0f}℃
💨 最大风速：{weather['wind']:.0f} km/h
🌬️ 最大阵风：{weather['gust']:.0f} km/h
❄️ 预计降雪：{weather['snow']:.1f} cm
☔ 降水概率：{weather['rain']:.0f}%

👔 穿衣建议：
{weather['advice']}"""

        alerts = weather["alerts"]

    except Exception as e:

        print("天气获取失败：", e)

        weather_text = (
            "🌤 天气数据暂时无法获取\n"
            "请出门前查看当地天气。"
        )

        alerts = []

    # 里程碑
    if upcoming:

        next_milestone = upcoming[0]

        milestone_text = (
            f"🎯 下一个目标：第 "
            f"{next_milestone['days']:,} 天\n"
            f"还差 {next_milestone['remaining']} 天\n"
            f"预计日期：{format_date(next_milestone['date'])}"
        )

    else:

        milestone_text = "🎯 已完成所有预设里程碑！"

    # 80岁进度条
    life_text = f"""❤️ 你来到这个世界的第

       {life['days']:,} 天

⏳ 已经生活 {life['weeks']:,} 个完整星期
🕒 约 {life['hours']:,} 小时

🌍 假设人生长度：80岁

{life['progress_bar']}
已走过：{life['progress']:.2f}%

剩余：约 {life['remaining']:,} 天"""

    # 特殊里程碑
    milestone_notice = ""

    if reached:

        milestone_notice = (
            "\n\n🎉🎉🎉 人生里程碑！\n"
            + "\n".join(
                f"恭喜你来到人生第 {x:,} 天！"
                for x in reached
            )
        )

    birthday_notice = ""

    if birthday["is_birthday"]:

        birthday_notice = (
            "\n\n🎂 今天是你的农历生日！"
            "\n祝你生日快乐！"
        )

    body = f"""🌅 早安，今天也要好好生活

📅 {format_date(today)} {weekday}
🧧 {lunar_text}

━━━━━━━━━━━━━━

{weather_text}

━━━━━━━━━━━━━━

{life_text}

━━━━━━━━━━━━━━

🎂 {birthday['text']}

{milestone_text}

━━━━━━━━━━━━━━

📆 今年第 {progress['year_day']} / {progress['year_days']} 天
📊 年度进度：{progress['year']:.2f}%

🗓 本月第 {progress['month_day']} / {progress['month_days']} 天
📊 月度进度：{progress['month']:.2f}%

📅 本周进度：{progress['week']:.2f}%

━━━━━━━━━━━━━━

✨ 今日{quote_category}语录：

{quote}

{birthday_notice}
{milestone_notice}

愿你眼里有光，心中有方向。
今天也要好好生活。❤️
"""

    return today, body, life, birthday, alerts, reached


# ==================================================
# 14. 主程序
# ==================================================

def main():

    print("=" * 50)
    print("LifeCounter V2.0")
    print("=" * 50)

    today, body, life, birthday, alerts, reached = (
        build_message()
    )

    print(body)

    # 每日早报
    print("\n正在发送每日早报...")

    result = bark_push(
        "🌅 每日人生计时器",
        body
    )

    print("每日早报推送成功：", result)

    # 独立生日祝福
    if birthday["is_birthday"]:

        greeting = birthday_greeting(
            today,
            life["days"]
        )

        print("\n正在发送生日祝福...")

        result = bark_push(
            "🎂 生日快乐！",
            greeting
        )

        print("生日祝福推送成功：", result)

    # 独立里程碑
    for target in reached:

        milestone_body = f"""🎉 恭喜你！

今天是你来到这个世界的第 {target:,} 天！

从出生到今天，你已经走过了
{target:,} 个独一无二的日子。

感谢过去的自己，也期待未来的自己。

继续勇敢生活，继续探索世界。❤️"""

        bark_push(
            f"🏆 人生里程碑 · {target:,} 天",
            milestone_body
        )

        print(f"第 {target} 天里程碑推送成功")

    # 天气预警独立推送
    for alert in alerts:

        print("天气风险：", alert)

        bark_push(
            "⚠️ 吉木乃县天气预警",
            alert
        )

    print("\n全部任务执行完成！")
    print("=" * 50)


if __name__ == "__main__":

    try:
        main()

    except Exception as e:

        print("\n程序执行失败：", str(e))
        sys.exit(1)
