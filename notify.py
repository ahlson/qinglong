
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import requests


# Bark 配置
push_config = {
    "BARK_PUSH": os.getenv("BARK_PUSH", ""),
    "BARK_ARCHIVE": os.getenv("BARK_ARCHIVE", ""),
    "BARK_GROUP": os.getenv("BARK_GROUP", ""),
    "BARK_SOUND": os.getenv("BARK_SOUND", ""),
    "BARK_ICON": os.getenv("BARK_ICON", ""),
    "BARK_LEVEL": os.getenv("BARK_LEVEL", ""),
    "BARK_URL": os.getenv("BARK_URL", ""),
}


def bark(title: str, content: str, **kwargs):
    """Bark 推送"""

    config = {**push_config, **kwargs}
    bark_push = config.get("BARK_PUSH")

    if not bark_push:
        print("Bark 未配置，跳过推送")
        return

    url = (
        bark_push
        if bark_push.startswith("http")
        else f"https://api.day.app/{bark_push}"
    )

    data = {
        "title": title,
        "body": content,
    }

    params = {
        "BARK_ARCHIVE": "isArchive",
        "BARK_GROUP": "group",
        "BARK_SOUND": "sound",
        "BARK_ICON": "icon",
        "BARK_LEVEL": "level",
        "BARK_URL": "url",
    }

    for key, value in params.items():
        if config.get(key):
            data[value] = config[key]

    try:
        response = requests.post(
            url,
            json=data,
            headers={
                "Content-Type": "application/json;charset=utf-8"
            },
            timeout=15
        )

        response.raise_for_status()
        result = response.json()

        if result.get("code") == 200:
            print("Bark 推送成功！")
        else:
            print(f"Bark 推送失败：{result}")

    except Exception as e:
        print(f"Bark 推送异常：{e}")


def send(title: str, content: str,
         ignore_default_config: bool = False, **kwargs):
    """兼容青龙 notify.send() 调用"""

    if not content:
        print(f"{title} 推送内容为空！")
        return

    bark(title, content, **kwargs)


def main():
    send("Bark 测试", "青龙 Bark 推送服务运行正常！")


if __name__ == "__main__":
    main()
