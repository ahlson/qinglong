
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
52frp 青龙管理助手 V1.0
功能：账户、流量、套餐、隧道、节点查询；隧道启动/禁用；Bark 推送
环境变量：FRP52_TOKEN、BARK_URL
1. 查询类参数
account 查询 52frp 账户信息 账户余额、账户相关信息
tunnels 查询所有隧道 隧道 ID、名称、状态、节点等
traffic 查询流量使用情况 已用流量、剩余流量等
packages 查询套餐信息 套餐余量、有效期等
nodes 查询节点信息 节点列表、节点负载等
2. 操作类参数
enable 启用指定隧道 enable 12345
disable 禁用指定隧道 disable 12345
其中12345：隧道 ID，需要替换成你自己的实际 ID。

示例
task 52frp/52frp.py enable 12345
"""

import os
import sys
import json
import argparse
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime
from typing import Any

BASE_URL = "https://www.52frp.com/api/v1"
TOKEN = os.getenv("FRP52_TOKEN", "").strip()
BARK_URL = os.getenv("BARK_URL", "").strip()
TIMEOUT = 15
GIB = 1024 ** 3


def gb(value):
    try:
        return f"{int(value or 0) / GIB:.2f} GB"
    except (ValueError, TypeError):
        return "未知"


def fmt_time(value):
    try:
        return datetime.fromtimestamp(int(value)).strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError, OSError):
        return "未知"


def api(method, path, body=None):
    """调用 52frp API"""
    if not TOKEN:
        raise RuntimeError("缺少环境变量 FRP52_TOKEN")

    url = BASE_URL + path
    data = None

    headers = {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/json",
        "User-Agent": "52frp-QingLong/1.0"
    }

    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        url, data=data, headers=headers, method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8")
            obj = json.loads(detail)
            message = obj.get("error", {}).get("message", detail)
        except Exception:
            message = str(e)
        raise RuntimeError(f"API HTTP {e.code}: {message}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"网络请求失败：{e.reason}")
    except json.JSONDecodeError:
        raise RuntimeError("API 返回的不是有效 JSON")

    if not result.get("ok"):
        error = result.get("error") or {}
        raise RuntimeError(
            f"{error.get('code', 'unknown')}: "
            f"{error.get('message', '未知 API 错误')}"
        )

    return result.get("data")


def bark(title, message, level="active"):
    """Bark 推送，推送失败不影响主任务"""
    if not BARK_URL:
        return

    try:
        base = BARK_URL.rstrip("/")
        parts = urllib.parse.urlsplit(base)

        if parts.scheme not in ("http", "https") or not parts.netloc:
            print("[Bark] URL 格式不正确")
            return

        url = (
            base + "/" +
            urllib.parse.quote(title, safe="") + "/" +
            urllib.parse.quote(message, safe="")
        )

        separator = "&" if "?" in url else "?"
        url += separator + urllib.parse.urlencode({
            "group": "52frp",
            "level": level,
            "isArchive": "1",
            "icon": "https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/qinglong.png"
        })

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "52frp-QingLong/1.0"}
        )

        with urllib.request.urlopen(req, timeout=10) as response:
            response.read()

        print("[Bark] 推送成功")
    except Exception as e:
        print(f"[Bark] 推送失败：{e}")


def get_account():
    return api("GET", "/account")


def get_tunnels():
    result = []
    page = 1

    while True:
        data = api(
            "GET",
            f"/tunnels?page={page}&page_size=100"
        )
        items = data.get("list", [])
        result.extend(items)

        if len(result) >= int(data.get("total", len(result))):
            break
        if not items:
            break

        page += 1

    return result


def get_packages():
    result = []
    page = 1

    while True:
        data = api(
            "GET",
            f"/packages?page={page}&page_size=100"
        )
        items = data.get("list", [])
        result.extend(items)

        if len(result) >= int(data.get("total", len(result))):
            break
        if not items:
            break

        page += 1

    return result


def get_traffic():
    return api("GET", "/traffic/stats")


def get_nodes():
    return api("GET", "/nodes")


def get_node_load():
    return api("GET", "/nodes/load")


def tunnel_status(tunnel):
    status = str(tunnel.get("status", ""))

    return {
        "0": "已启用",
        "1": "已禁用",
        "2": "流量用尽",
        "3": "已封禁"
    }.get(status, "未知状态(" + status + ")")


def tunnel_online(tunnel):
    return "在线" if tunnel.get("is_online") else "离线"


def print_header(title):
    print("\n" + "=" * 38)
    print("52frp · " + title)
    print("=" * 38)


def task_account():
    print_header("账户总览")

    account = get_account()
    traffic = account.get("traffic") or {}
    proxies = account.get("proxies") or {}

    status = {
        "0": "正常",
        "1": "已停用",
        "3": "已封禁"
    }.get(str(account.get("status")), "未知")

    lines = [
        f"账号：{account.get('nickname') or account.get('username') or '未知'}",
        f"账户状态：{status}",
        f"账户余额：{account.get('balance', 0)} 元",
        f"实名状态：{'已实名' if account.get('identity_verified') else '未实名'}",
        f"隧道数量：{proxies.get('use', 0)} / "
        f"{'不限' if proxies.get('max', -1) == -1 else proxies.get('max')}",
        f"套餐剩余：{gb(traffic.get('package_remaining'))}",
        f"签到剩余：{gb(traffic.get('sign_remaining'))}",
        f"总剩余：{gb(traffic.get('total_remaining'))}",
    ]

    print("\n".join(lines))
    bark("52frp 账户总览", "\n".join(lines))


def task_tunnels():
    print_header("隧道列表")

    tunnels = get_tunnels()
    lines = []

    if not tunnels:
        lines.append("当前没有隧道")

    for t in tunnels:
        line = (
            f"#{t.get('id')} {t.get('proxy_name')}\n"
            f"状态：{tunnel_status(t)}\n"
            f"客户端：{tunnel_online(t)}\n"
            f"类型：{str(t.get('proxy_type', '')).upper()}\n"
            f"本地：{t.get('local_ip')}:{t.get('local_port')}\n"
            f"远程端口：{t.get('remote_port') or '-'}\n"
            f"节点：{t.get('node_name') or t.get('node_id')}\n"
            f"累计入站：{gb(t.get('traffic_in'))}\n"
            f"累计出站：{gb(t.get('traffic_out'))}"
        )
        lines.append(line)
        print("\n" + line + "\n" + "-" * 30)

    bark("52frp 隧道列表", "\n\n".join(lines))


def task_traffic():
    print_header("流量统计")

    data = get_traffic()

    labels = {
        "today_traffic": "今日流量",
        "yesterday_traffic": "昨日流量",
        "month_traffic": "本月流量",
        "last_month_traffic": "上月流量",
        "used_traffic": "已用流量",
        "remaining_traffic": "剩余流量",
        "total_traffic": "总流量",
        "inbound": "上行流量",
        "outbound": "下行流量",
    }

    lines = []
    for key, label in labels.items():
        if key in data:
            lines.append(f"{label}：{gb(data[key])}")

    if not lines:
        lines.append("API 未返回流量统计字段")

    print("\n".join(lines))
    bark("52frp 流量统计", "\n".join(lines))


def task_packages():
    print_header("套餐信息")

    packages = get_packages()
    lines = []

    if not packages:
        lines.append("没有查询到套餐")

    for p in packages:
        traffic = p.get("traffic")
        remaining = p.get("remaining_traffic")

        traffic_text = (
            "不限流量" if traffic == -1
            else gb(traffic)
        )

        remain_text = (
            "不限流量" if traffic == -1
            else gb(remaining)
        )

        line = (
            f"套餐 ID：{p.get('id')}\n"
            f"套餐组：{p.get('order_id') or '-'}\n"
            f"总流量：{traffic_text}\n"
            f"剩余流量：{remain_text}\n"
            f"上行：{p.get('inbound', '未知')} KB/s\n"
            f"下行：{p.get('outbound', '未知')} KB/s\n"
            f"隧道数：{p.get('proxies', '未知')}\n"
            f"节点范围：{p.get('scope', '未知')}\n"
            f"到期时间：{fmt_time(p.get('expires_at'))}\n"
            f"自动续费：{'开启' if p.get('auto_renew') else '关闭'}"
        )

        lines.append(line)
        print("\n" + line + "\n" + "-" * 30)

    bark("52frp 套餐信息", "\n\n".join(lines))


def task_nodes():
    print_header("节点状态")

    nodes = get_nodes()
    loads = get_node_load()
    lines = []

    if isinstance(nodes, list):
        for n in nodes:
            node_id = str(n.get("id"))
            load = loads.get(node_id, "未知") if isinstance(loads, dict) else "未知"

            line = (
                f"{n.get('friendly_name') or n.get('name')}\n"
                f"节点 ID：{node_id}\n"
                f"可用：{'是' if n.get('available') else '否'}\n"
                f"负载：{load}"
            )
            lines.append(line)
            print("\n" + line)

    if not lines:
        lines.append("没有获取到节点信息")

    bark("52frp 节点状态", "\n\n".join(lines))


def find_tunnel(identifier):
    tunnels = get_tunnels()
    matches = [
        t for t in tunnels
        if str(t.get("id")) == str(identifier)
        or str(t.get("proxy_name", "")).lower() == str(identifier).lower()
    ]

    if not matches:
        raise RuntimeError(f"找不到隧道：{identifier}")

    if len(matches) > 1:
        raise RuntimeError("隧道名称匹配到多个结果，请使用隧道 ID")

    return matches[0]


def change_tunnel(identifier, target):
    action = "启动" if target == "enable" else "禁用"
    print_header(action + "隧道")

    tunnel = find_tunnel(identifier)
    tunnel_id = tunnel.get("id")
    name = tunnel.get("proxy_name")
    old_status = str(tunnel.get("status"))

    print(f"隧道：{name}")
    print(f"隧道 ID：{tunnel_id}")
    print(f"当前状态：{tunnel_status(tunnel)}")

    if old_status == "3":
        raise RuntimeError("该隧道已被封禁，不能通过开关解除封禁")

    if target == "enable" and old_status == "0":
        msg = f"{name} 已经启用，无需重复操作"
        print(msg)
        bark("52frp 无需操作", msg)
        return

    if target == "disable" and old_status == "1":
        msg = f"{name} 已经禁用，无需重复操作"
        print(msg)
        bark("52frp 无需操作", msg)
        return

    # 2 = 流量用尽。禁用无需切换，启动时允许尝试恢复。
    if target == "disable" and old_status == "2":
        msg = f"{name} 当前流量已用尽，无需执行禁用"
        print(msg)
        bark("52frp 隧道状态", msg)
        return

    # toggle 是反转操作，先读状态再调用。
    api("POST", f"/tunnels/{tunnel_id}/toggle", {})

    # 重新查询验证结果
    verified = find_tunnel(tunnel_id)
    new_status = str(verified.get("status"))

    expected = "0" if target == "enable" else "1"
    success = new_status == expected

    result = "成功" if success else "未达到目标状态"

    msg = (
        f"操作：{action}\n"
        f"隧道：{name}\n"
        f"ID：{tunnel_id}\n"
        f"操作结果：{result}\n"
        f"当前状态：{tunnel_status(verified)}\n"
        f"客户端在线：{tunnel_online(verified)}\n"
        f"节点：{verified.get('node_name') or verified.get('node_id')}\n"
        f"远程端口：{verified.get('remote_port') or '-'}"
    )

    print(msg)
    bark(
        f"52frp 隧道{action}{result if success else '异常'}",
        msg,
        "active" if success else "timeSensitive"
    )

    if not success:
        raise RuntimeError("操作后状态验证失败，请检查 API 和隧道状态")


def main():
    parser = argparse.ArgumentParser(
        description="52frp 青龙管理助手"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    for command in (
        "account", "tunnels", "traffic", "packages", "nodes"
    ):
        sub.add_parser(command)

    enable_parser = sub.add_parser("enable")
    enable_parser.add_argument("tunnel", help="隧道 ID 或名称")

    disable_parser = sub.add_parser("disable")
    disable_parser.add_argument("tunnel", help="隧道 ID 或名称")

    args = parser.parse_args()

    actions = {
        "account": task_account,
        "tunnels": task_tunnels,
        "traffic": task_traffic,
        "packages": task_packages,
        "nodes": task_nodes,
    }

    try:
        if args.command in actions:
            actions[args.command]()
        elif args.command == "enable":
            change_tunnel(args.tunnel, "enable")
        elif args.command == "disable":
            change_tunnel(args.tunnel, "disable")

        print("\n任务执行完成")

    except Exception as e:
        error = str(e)
        print(f"\n任务执行失败：{error}")
        bark("52frp 执行失败", error, "timeSensitive")
        sys.exit(1)


if __name__ == "__main__":
    main()
