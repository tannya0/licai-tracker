import json
import os
import re
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

TARGET_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

def fetch_product_info_and_history(code):
    """
    抓取理财产品的真实成立日期、基准面值和净值序列
    """
    records = []
    found_start_date = None
    prod_name = code

    # 1. 查询中行理财产品详情（获取官方成立日期/发行日）
    info_url = f"https://www.bocwm.cn/api/portal/product/detail?productCode={code}"
    try:
        r = requests.get(info_url, headers=HEADERS, timeout=6)
        if r.status_code == 200:
            p_data = r.json().get("data", {})
            prod_name = p_data.get("productName") or p_data.get("prodName") or code
            found_start_date = (p_data.get("setupDate") or p_data.get("establishDate") or p_data.get("issueStartDate") or "")[:10]
    except Exception:
        pass

    # 2. 查询中行历史净值接口 (拉取成立至今的净值走势)
    history_url = "https://ebsnew.boc.cn/SAP/bocop/unlogin/ezdb/app/ten_thou_tevenue_list_info"
    payload = {"strBakCode": code, "fundCycle": "all"}
    
    try:
        resp = requests.post(history_url, json=payload, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            res_json = resp.json()
            items = res_json.get("items") or res_json.get("data") or []
            if not found_start_date and res_json.get("setupDate"):
                found_start_date = str(res_json.get("setupDate"))[:10]
            if res_json.get("prodName"):
                prod_name = res_json.get("prodName")

            for it in items:
                d = (it.get("date") or it.get("publishDate") or "")[:10].replace("/", "-")
                nav_val = it.get("nav") or it.get("unitNet") or it.get("shareNetWorth")
                acc_val = it.get("accumNav") or it.get("accumulatedNet") or nav_val
                if d and nav_val:
                    records.append({
                        "code": code,
                        "name": prod_name,
                        "date": d,
                        "nav": float(nav_val),
                        "accum_nav": float(acc_val) if acc_val else float(nav_val)
                    })
    except Exception as e:
        print(f"[{code}] 接口1略过: {e}")

    # 3. 补充备用通道
    if len(records) < 5:
        try:
            alt_url = f"https://www.bocwm.cn/api/portal/product/historyNetWorth?productCode={code}"
            r = requests.get(alt_url, headers=HEADERS, timeout=6)
            if r.status_code == 200:
                for it in r.json().get("data", []):
                    d = (it.get("releaseDate") or it.get("date") or "")[:10].replace("/", "-")
                    nav = it.get("shareNetWorth") or it.get("nav")
                    if d and nav:
                        records.append({
                            "code": code,
                            "name": prod_name,
                            "date": d,
                            "nav": float(nav),
                            "accum_nav": float(it.get("cumulativeNetWorth", nav))
                        })
        except Exception:
            pass

    records.sort(key=lambda x: x["date"])
    # 如果接口未直接返回 setupDate，则默认以历史记录中最早的一天作为成立日
    actual_start_date = found_start_date if found_start_date else (records[0]["date"] if records else datetime.now().strftime("%Y-%m-%d"))

    for r in records:
        r["start_date"] = actual_start_date

    print(f"[{code}] 成立日: {actual_start_date} | 累计净值历史: {len(records)} 条")
    return records

def main():
    existing = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    db_map = {f"{it['code']}_{it['date']}": it for it in existing}

    print(f"==== 开始拉取 {len(TARGET_CODES)} 只理财产品成立信息与净值序列 ====")
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = executor.map(fetch_product_info_and_history, TARGET_CODES)
        for series in results:
            for item in series:
                db_map[f"{item['code']}_{item['date']}"] = item

    final_list = list(db_map.values())
    final_list.sort(key=lambda x: (x["code"], x["date"]))

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"==== 同步完成，历史总记录: {len(final_list)} 条 ====")

if __name__ == "__main__":
    main()
