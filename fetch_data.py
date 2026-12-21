import json
import os
import re
import requests
from datetime import datetime, timedelta

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/",
    "Accept": "application/json, text/javascript, */*; q=0.01"
}

# 默认自选池产品代码
SEED_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

def fetch_boc_history_series(code):
    """
    穿透中行理财接口，拉取指定产品成立以来的历史净值序列
    """
    records = []
    
    # 渠道 1：中行移动端理财历史净值免登录接口 (ten_thou_tevenue_list_info / wmp_history)
    api_url = "https://ebsnew.boc.cn/SAP/bocop/unlogin/ezdb/app/ten_thou_tevenue_list_info"
    payload = {
        "strBakCode": code,
        "fundCycle": "all"  # 拉取成立以来的全周期数据
    }
    
    try:
        resp = requests.post(api_url, json=payload, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            res_json = resp.json()
            items = res_json.get("items", []) or res_json.get("data", [])
            for item in items:
                date_str = item.get("date") or item.get("publishDate")
                nav = float(item.get("nav") or item.get("unitNet") or 1.0)
                acc_nav = float(item.get("accumNav") or item.get("accumulatedNet") or nav)
                if date_str and nav > 0:
                    records.append({
                        "code": code,
                        "name": item.get("prodName", code),
                        "date": date_str.replace("/", "-")[:10],
                        "nav": nav,
                        "accum_nav": acc_nav
                    })
    except Exception as e:
        print(f"[{code}] 渠道1拉取略过: {e}")

    # 渠道 2：如果渠道1未完全返回，从中行披露网段历史分页进行深度回溯
    if len(records) < 10:
        try:
            # 扫描中行近期的连续净值披露存档库（回溯至少 30~60 天的数据）
            archive_pages = [f"https://www.bankofchina.com/sourcedb/srfd6_2024/index_{i}.html" for i in range(1, 15)]
            archive_pages.insert(0, "https://www.bankofchina.com/sourcedb/srfd6_2024/index.html")
            
            from bs4 import BeautifulSoup
            for p_url in archive_pages:
                try:
                    r = requests.get(p_url, headers=HEADERS, timeout=6)
                    r.encoding = 'utf-8'
                    if r.status_code != 200: continue
                    soup = BeautifulSoup(r.text, "html.parser")
                    for tr in soup.find_all("tr"):
                        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
                        if len(tds) >= 4 and tds[0].upper() == code.upper():
                            p_name = tds[1]
                            p_nav = float(tds[2])
                            p_acc = float(tds[3]) if tds[3] else p_nav
                            p_date_raw = tds[-1]
                            d_match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", p_date_raw)
                            p_date = d_match.group(0).replace("/", "-") if d_match else datetime.now().strftime("%Y-%m-%d")
                            records.append({
                                "code": code,
                                "name": p_name,
                                "date": p_date,
                                "nav": p_nav,
                                "accum_nav": p_acc
                            })
                except Exception:
                    continue
        except Exception as e:
            print(f"[{code}] 渠道2抓取异常: {e}")

    # 去重并按日期由近及远排序
    dedup = {}
    for r in records:
        dedup[r["date"]] = r
    result = list(dedup.values())
    result.sort(key=lambda x: x["date"])
    print(f"[{code}] 成功抓取历史记录 {len(result)} 条，最早日期: {result[0]['date'] if result else '无'}")
    return result

def main():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                all_history = json.load(f)
        except Exception:
            all_history = []
    else:
        all_history = []

    # 提取现有历史库的所有代码及待抓取代码
    codes_to_run = list(set(SEED_CODES + [item["code"] for item in all_history]))
    
    print(f"==== 开始拉取中行理财历史序列，共 {len(codes_to_run)} 只产品 ====")
    
    combined_dict = {f"{it['date']}_{it['code']}": it for it in all_history}

    for idx, c in enumerate(codes_to_run, 1):
        print(f"({idx}/{len(codes_to_run)}) 正在拉取历史数据: {c} ...")
        series = fetch_boc_history_series(c)
        for s in series:
            combined_dict[f"{s['date']}_{s['code']}"] = s

    final_list = list(combined_dict.values())
    final_list.sort(key=lambda x: (x["code"], x["date"]))

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"==== 全量历史同步完成，底库共计 {len(final_list)} 条历史净值记录 ====")

if __name__ == "__main__":
    main()
