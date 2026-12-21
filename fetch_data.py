import json
import os
import requests
from concurrent.futures import ThreadPoolExecutor

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 BocInfore/3.2.0",
    "Referer": "https://ebsnew.boc.cn/",
    "Content-Type": "application/json;charset=UTF-8",
    "Accept": "application/json, text/plain, */*"
}

# 监控的 21 只理财产品代码
TARGET_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

def fetch_single_product_history(code):
    """
    直连中行理财移动端/门户历史走势接口，一次性获取该产品历史以来的净值序列
    """
    records = []
    
    # 接口 1: 中行理财历史走势公开 API (fundCycle=all 拉取全历史)
    url = "https://ebsnew.boc.cn/SAP/bocop/unlogin/ezdb/app/ten_thou_tevenue_list_info"
    payload = {
        "strBakCode": code,
        "fundCycle": "all"
    }
    
    try:
        resp = requests.post(url, json=payload, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            items = data.get("items") or data.get("data") or data.get("list") or []
            p_name = data.get("prodName") or code
            
            for it in items:
                d = it.get("date") or it.get("publishDate") or it.get("pDate")
                # 兼容不同字段：nav(单位净值), accumNav(累计净值)
                nav_val = it.get("nav") or it.get("unitNet") or it.get("shareNetWorth")
                acc_val = it.get("accumNav") or it.get("accumulatedNet") or nav_val
                
                if d and nav_val:
                    d_clean = d.replace("/", "-")[:10]
                    records.append({
                        "code": code,
                        "name": it.get("prodName") or p_name,
                        "date": d_clean,
                        "nav": float(nav_val),
                        "accum_nav": float(acc_val) if acc_val else float(nav_val)
                    })
    except Exception as e:
        print(f"[{code}] 渠道1拉取跳过: {e}")

    # 接口 2: 中银理财公司专用历史走势备用通道
    if not records:
        try:
            alt_url = f"https://www.bocwm.cn/api/portal/product/historyNetWorth?productCode={code}"
            r = requests.get(alt_url, headers=HEADERS, timeout=6)
            if r.status_code == 200:
                res = r.json()
                items = res.get("data", []) or []
                for it in items:
                    d = it.get("releaseDate") or it.get("date")
                    nav = it.get("shareNetWorth") or it.get("nav")
                    if d and nav:
                        records.append({
                            "code": code,
                            "name": it.get("productName", code),
                            "date": d[:10].replace("/", "-"),
                            "nav": float(nav),
                            "accum_nav": float(it.get("cumulativeNetWorth", nav))
                        })
        except Exception as e:
            print(f"[{code}] 渠道2备用通道跳过: {e}")

    print(f"[{code}] 完成历史同步，获取有效记录: {len(records)} 条")
    return records

def main():
    # 读取已有的历史底库
    existing = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    db_map = {f"{it['code']}_{it['date']}": it for it in existing}

    print(f"==== 开始拉取 {len(TARGET_CODES)} 只理财产品历史以来的净值数据 ====")
    
    # 采用 4 线程并发，既不会触发风控，又能 10 秒内收敛
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = executor.map(fetch_single_product_history, TARGET_CODES)
        for series in results:
            for item in series:
                db_map[f"{item['code']}_{item['date']}"] = item

    final_list = list(db_map.values())
    final_list.sort(key=lambda x: (x["code"], x["date"]))

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"==== 历史全量对齐完成！当前数据库历史沉淀总计: {len(final_list)} 条记录 ====")

if __name__ == "__main__":
    main()
