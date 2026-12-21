import json
import os
import time
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

DATA_FILE = "data.json"

# 请求头模拟真实浏览器，避免被中行反爬拦截
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.bocwm.cn/"
}

# 监控的 21 只理财产品代码
TARGET_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

def fetch_bocwm_history(code):
    """
    通道一：中银理财官方门户大页数深度查询
    支持一次性拉取最多 1000 条历史净值
    """
    records = []
    prod_name = code
    start_date = None

    url = f"https://www.bocwm.cn/api/portal/product/historyNetWorth?productCode={code}&pageNo=1&pageSize=1000"
    try:
        res = requests.get(url, headers=HEADERS, timeout=10)
        if res.status_code == 200:
            data = res.json()
            items = data.get("data") or []
            if isinstance(items, dict):
                items = items.get("list") or items.get("rows") or []

            for item in items:
                d = (item.get("releaseDate") or item.get("date") or item.get("publishDate") or "")[:10].replace("/", "-")
                nav = item.get("shareNetWorth") or item.get("nav") or item.get("unitNet")
                accum_nav = item.get("cumulativeNetWorth") or item.get("accumNav") or nav
                name = item.get("productName") or item.get("prodName")
                if name:
                    prod_name = name
                if item.get("setupDate") or item.get("establishDate"):
                    start_date = str(item.get("setupDate") or item.get("establishDate"))[:10]

                if d and nav:
                    records.append({
                        "code": code,
                        "name": prod_name,
                        "date": d,
                        "nav": float(nav),
                        "accum_nav": float(accum_nav) if accum_nav else float(nav)
                    })
    except Exception as e:
        print(f"[{code}] 通道1 (bocwm.cn) 请求跳过: {e}")

    return records, prod_name, start_date

def fetch_boc_history(code):
    """
    通道二：中行个人金融公开服务走势接口
    尝试 5 年周期 ('5y') 与全量周期 ('all')
    """
    records = []
    prod_name = code
    start_date = None
    url = "https://ebsnew.boc.cn/SAP/bocop/unlogin/ezdb/app/ten_thou_tevenue_list_info"

    for cycle in ["5y", "all", "1y"]:
        payload = {"strBakCode": code, "fundCycle": cycle}
        try:
            res = requests.post(url, json=payload, headers=HEADERS, timeout=10)
            if res.status_code == 200:
                data = res.json()
                items = data.get("items") or data.get("data") or []
                if data.get("prodName"):
                    prod_name = data.get("prodName")
                if data.get("setupDate"):
                    start_date = str(data.get("setupDate"))[:10]

                for it in items:
                    d = (it.get("date") or it.get("publishDate") or "")[:10].replace("/", "-")
                    nav = it.get("nav") or it.get("unitNet") or it.get("shareNetWorth")
                    accum_nav = it.get("accumNav") or it.get("accumulatedNet") or nav
                    if d and nav:
                        records.append({
                            "code": code,
                            "name": prod_name,
                            "date": d,
                            "nav": float(nav),
                            "accum_nav": float(accum_nav) if accum_nav else float(nav)
                        })
                if records:
                    break  # 如果当前周期成功拉出数据，跳出尝试
        except Exception:
            continue

    return records, prod_name, start_date

def fetch_single_product(code):
    """
    聚合多通道数据并进行去重排序
    """
    all_records = []
    final_name = code
    official_start = None

    # 1. 尝试通道一（中银理财门户）
    r1, name1, s1 = fetch_bocwm_history(code)
    all_records.extend(r1)
    if name1 != code:
        final_name = name1
    if s1:
        official_start = s1

    # 2. 如果通道一数据量偏少（小于 10 条），调用通道二补充
    if len(all_records) < 10:
        r2, name2, s2 = fetch_boc_history(code)
        all_records.extend(r2)
        if name2 != code:
            final_name = name2
        if s2:
            official_start = s2

    # 3. 按日期去重与正序排列
    unique_map = {}
    for r in all_records:
        r["name"] = final_name
        unique_map[r["date"]] = r

    clean_records = sorted(unique_map.values(), key=lambda x: x["date"])

    # 4. 成立日逻辑判断：
    # 优先取官方字段；若官方未返回，则仅在历史跨度超过 30 天时才采用最早记录日，杜绝将近两天的日期误作成立日
    if official_start:
        final_start_date = official_start
    elif len(clean_records) >= 2:
        d_first = datetime.strptime(clean_records[0]["date"], "%Y-%m-%d")
        d_last = datetime.strptime(clean_records[-1]["date"], "%Y-%m-%d")
        if (d_last - d_first).days >= 30:
            final_start_date = clean_records[0]["date"]
        else:
            final_start_date = "-"
    else:
        final_start_date = "-"

    for r in clean_records:
        r["start_date"] = final_start_date

    print(f"[{code}] 产品: {final_name[:10]} | 成功抓取历史: {len(clean_records)} 天 | 认定成立日: {final_start_date}")
    return clean_records

def main():
    # 读取本地已有的历史库，实现增量滚雪球存储
    existing_records = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing_records = json.load(f)
        except Exception:
            existing_records = []

    # 使用 code + date 作为全局主键，防止历史记录被冲掉
    database = {f"{it['code']}_{it['date']}": it for it in existing_records}
    print(f"--> 本地底库现有记录: {len(database)} 条")
    print(f"--> 开始穿透拉取 {len(TARGET_CODES)} 只产品的历史净值...")

    # 使用并发线程池快速拉取
    with ThreadPoolExecutor(max_workers=5) as executor:
        results = executor.map(fetch_single_product, TARGET_CODES)
        for series in results:
            for item in series:
                database[f"{item['code']}_{item['date']}"] = item

    final_list = sorted(list(database.values()), key=lambda x: (x["code"], x["date"]))

    # 写入最终的 data.json
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"--> 抓取完成！更新后底库总记录: {len(final_list)} 条")

if __name__ == "__main__":
    main()
