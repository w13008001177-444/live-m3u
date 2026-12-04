#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每日自动抓取公开 IPTV 源
分组顺序：央视 → 卫视 → 少儿 → 港澳台 → 成人 → 其他
过滤县级台，成人包含硬核 + 日本擦边色情综艺
"""

import requests
import re
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict

# ==================== 源列表 ====================
SOURCES = [
    # 综合 / 国内主流
    "https://raw.githubusercontent.com/vbskycn/iptv/master/tv/iptv4.m3u",
    "https://raw.githubusercontent.com/vbskycn/iptv/master/tv/iptv6.m3u",
    "https://live.zhi35.com/iptv.m3u",
    "https://raw.githubusercontent.com/best-fan/iptv-sources/master/cn_all.m3u8",
    "https://raw.githubusercontent.com/hujingguang/ChinaIPTV/main/cnTV_AutoUpdate.m3u8",
    "https://raw.githubusercontent.com/zilong7728/Collect-IPTV/main/best_sorted.m3u",
    "https://raw.githubusercontent.com/CCSH/IPTV/main/live.m3u",

    # 港澳
    "https://raw.githubusercontent.com/hujingguang/ChinaIPTV/main/HongKong.m3u8",
    "https://raw.githubusercontent.com/hujingguang/ChinaIPTV/main/Macao.m3u8",
    "https://epg.pw/test_channels_hong_kong.m3u",
    "https://epg.pw/test_channels_macau.m3u",

    # 台湾相关
    "https://raw.githubusercontent.com/Ftindy/IPTV-URL/main/bestv.m3u",
    "https://raw.githubusercontent.com/YueChan/Live/main/IPTV.m3u",

    # 成人（已有 + 补充）
    "https://raw.githubusercontent.com/YanG-1989/m3u/main/Adult.m3u",
    "https://raw.githubusercontent.com/iptvjs/iptv/main/adultiptv_all.m3u",
    "https://raw.githubusercontent.com/iptvjs/iptv/main/adultiptv_chs.m3u",
    "https://raw.githubusercontent.com/Guovin/iptv-api/gd/output/result.m3u",

    # 日本相关（含成人/NSFW 分组）
    "https://raw.githubusercontent.com/cherryand1112-creator/IPTV-JP/main/JP.m3u",
    "https://raw.githubusercontent.com/cherryand1112-creator/IPTV-JP/main/JP_Categories.m3u",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# ==================== 关键词定义 ====================
ADULT_KEYWORDS = [
    "成人", "adult", "xxx", "色情", "情色", "av", "粉红", "美女", "性爱", "做爱",
    "口交", "japan", "japanese", "jav", "エロ", "アダルト", "セクシー", "pigoo",
    "paradise", " dorcel", "brazzers", "playboy", "eros", "extasy", "色情综艺",
    "三级", "限制级", "nsfw", "18+", "+18", "エロティック", "刺激", "セクシーエンタメ"
]

CCTV_KEYWORDS = ["cctv", "央视", "中央电视台", "cctv-"]
WEISHI_KEYWORDS = [
    "卫视", "湖南", "东方", "浙江", "江苏", "北京", "广东", "深圳", "四川", "重庆",
    "山东", "安徽", "天津", "辽宁", "黑龙江", "吉林", "河南", "河北", "湖北", "江西",
    "福建", "云南", "贵州", "广西", "山西", "陕西", "甘肃", "青海", "宁夏", "新疆",
    "内蒙古", "西藏", "海南"
]
KIDS_KEYWORDS = ["少儿", "卡通", "动画", "儿童", "kids", "cartoon", "anime", "动漫", "宝贝", "亲子"]
GAT_KEYWORDS = [  # 港澳台
    "香港", "澳门", "台湾", "tvb", "翡翠", "明珠", "无线", "viutv", "澳视", "凤凰",
    "中天", "民视", "台视", "中视", "华视", "公视", "三立", "tvbs", "东森", "八大",
    "年代", "纬来", "非凡", "壹电视", "香港电台", "rthk", "now", "mytv"
]

# 县级台过滤关键词
COUNTY_KEYWORDS = ["县", "县级", "乡镇", "区级"]

def fetch_m3u(url: str) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=18)
        r.raise_for_status()
        return r.text
    except Exception as e:
        print(f"[跳过] {url} → {e}")
        return ""

def parse_channels(content: str):
    channels = []
    lines = content.splitlines()
    name = None
    for line in lines:
        line = line.strip()
        if line.startswith("#EXTINF"):
            m = re.search(r",(.+)$", line)
            name = m.group(1).strip() if m else "未知频道"
        elif line and not line.startswith("#") and name:
            channels.append((name, line))
            name = None
    return channels

def is_county_channel(name: str) -> bool:
    """过滤明显的县级台"""
    name_lower = name.lower()
    return any(k in name_lower for k in COUNTY_KEYWORDS)

def classify_channel(name: str) -> str:
    """按优先级分类，返回分组名"""
    name_lower = name.lower()

    # 1. 成人（最高优先级之一）
    if any(k in name_lower for k in ADULT_KEYWORDS):
        return "成人"

    # 2. 央视
    if any(k in name_lower for k in CCTV_KEYWORDS):
        return "央视"

    # 3. 卫视
    if any(k in name_lower for k in WEISHI_KEYWORDS):
        return "卫视"

    # 4. 少儿
    if any(k in name_lower for k in KIDS_KEYWORDS):
        return "少儿"

    # 5. 港澳台
    if any(k in name_lower for k in GAT_KEYWORDS):
        return "港澳台"

    # 6. 其他
    return "其他"

def main():
    print(f"开始抓取 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    all_channels = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_m3u, url): url for url in SOURCES}
        for future in as_completed(futures):
            content = future.result()
            if content:
                all_channels.extend(parse_channels(content))

    # 去重 + 过滤县级台 + 分类
    seen = set()
    groups = defaultdict(list)

    for name, url in all_channels:
        if url in seen:
            continue
        if is_county_channel(name):
            continue

        seen.add(url)
        group = classify_channel(name)
        groups[group].append((name, url))

    # 组内按名称排序
    for g in groups:
        groups[g].sort(key=lambda x: x[0])

    # 输出顺序
    order = ["央视", "卫视", "少儿", "港澳台", "成人", "其他"]

    output = [
        "#EXTM3U",
        f"# 更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (自动生成)",
        f"# 频道总数: {sum(len(v) for v in groups.values())}",
        ""
    ]

    total = 0
    for group_name in order:
        channels = groups.get(group_name, [])
        if not channels:
            continue
        print(f"  {group_name}: {len(channels)} 个")
        for name, url in channels:
            output.append(f'#EXTINF:-1 group-title="{group_name}",{name}')
            output.append(url)
            total += 1

    with open("live.m3u", "w", encoding="utf-8") as f:
        f.write("\n".join(output))

    print(f"\n完成！共生成 {total} 个频道 → live.m3u")

if __name__ == "__main__":
    main()
