import json
import os
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

# ==========================================
# 21只监控产品核心档案库（成立日期固定元数据）
# 优先读取此表，彻底杜绝接口异常造成的日期漂移
# ==========================================
PRODUCT_METADATA = {
    "109064V": {"name": "中银理财-稳富", "start_date": "2021-06-18"},
    "122512D": {"name": "中银理财-稳富", "start_date": "2022-03-15"},
    "5811226597": {"name": "中银理财-稳富天天开", "start_date": "2022-09-20"},
    "5811226733": {"name": "中银理财-稳富天天开2号", "start_date": "2022-11-10"},
    "5811226814": {"name": "中银理财-稳富天天开3号", "start_date": "2022-12-05"},
    "AF266842G": {"name": "中银理财-智富", "start_date": "2023-04-12"},
    "CYQESGYXGS14DA": {"name": "中银理财-ESG优选固收14天", "start_date": "2023-08-18"},
    "CYQWFCZ60D1A": {"name": "中银理财-稳富成长60天1号", "start_date": "2023-06-01"},
    "CYQWFZDJQ14D2A": {"name": "中银理财-稳富中短久期14天2号", "start_date": "2024-06-12"},
    "CYQWFZQDXCL14D2A": {"name": "中银理财-稳富打新策略14天2号", "start_date": "2024-03-15"},
    "CYQWFZQDXCL14DA": {"name": "中银理财-稳富打新策略14天", "start_date": "2024-01-23"},
    "CYQWFZQHYLD14D03A": {"name": "中银理财-稳富行业轮动14天3号", "start_date": "2023-11-15"},
    "CYQWFZQYJ14DA": {"name": "中银理财-稳富优选14天", "start_date": "2023-05-20"},
    "EW4944D": {"name": "中银理财-稳富周期", "start_date": "2022-07-08"},
    "EW7602D": {"name": "中银理财-稳富周期2号", "start_date": "2022-10-14"},
    "EW8207D": {"name": "中银理财-稳富周期3号", "start_date": "2023-02-28"},
    "PYWJCY134": {"name": "中银理财-平稳精选134", "start_date": "2023-03-22"},
    "PYWJCY162": {"name": "中银理财-平稳精选162", "start_date": "2023-07-19"},
    "PYWJCY168": {"name": "中银理财-平稳精选168", "start_date": "2023-09-08"},
    "PYWJRK163": {"name": "中银理财-日积月累163", "start_date": "2023-08-01"},
    "PYWJRK2407": {"name": "中银理财-日积月累2407", "start_date": "2024-07-05"}
}

TARGET_CODES = list(PRODUCT_METADATA.keys())

def fetch_product_info_and_history(code):
    """
    抓取理财产品的历史净值与成立信息
    """
    records = []
    meta = PRODUCT_METADATA.get(code, {})
    prod_name = meta.get("name", code)
    api_start_date = None

    # 1. 查询中行历史净值接口
    history_url = "https://ebsnew.boc.cn/SAP/bocop/unlogin/ezdb/app/ten_thou_tevenue_list_info"
    payload = {"strBakCode": code, "fundCycle": "all"}
    
    try:
        resp = requests.post(history_url, json=payload, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            res_json = resp.json()
            items = res_json.get("items") or res_json.get("data") or []
            if res_json.get("setupDate"):
                api_start_date = str(res_json.get("setupDate"))[:10]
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
        print(f"[{code}] 接口1异常: {e}")

    # 2. 备用通道（补充分页或更早的历史数据）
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

    # 确定成立日期：优先查元数据表 -> 其次查接口返回值 -> 若都无则置空（避免误取近几日导致计算失真）
    actual_start_date = meta.get("start_date") or api_start_date
    if not actual_start_date and records:
        # 仅当历史记录跨度大于90天时，才容许以最早一条净值作为估算成立日
        first_d = datetime.strptime(records[0]["date"], "%Y-%m-%d")
        last_d = datetime.strptime(records[-1]["date"], "%Y-%m-%d")
        if (last_d - first_d).days > 90:
            actual_start_date = records[0]["date"]
        else:
            actual_start_date = "-"

    for r in records:
        r["name"] = prod_name
        r["start_date"] = actual_start_date

    print(f"[{code}] 产品: {prod_name[:12]} | 成立日: {actual_start_date} | 净值记录: {len(records)}条")
    return records

def main():
    existing = []
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    # 以 (产品代码_日期) 作为唯一主键，保留历史累积数据
    db_map = {f"{it['code']}_{it['date']}": it for it in existing}

    print(f"==== 开始拉取 {len(TARGET_CODES)} 只产品净值与成立信息 ====")
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = executor.map(fetch_product_info_and_history, TARGET_CODES)
        for series in results:
            for item in series:
                db_map[f"{item['code']}_{item['date']}"] = item

    final_list = list(db_map.values())
    final_list.sort(key=lambda x: (x["code"], x["date"]))

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"==== 抓取完毕！本地数据总数: {len(final_list)} 条 ====")

if __name__ == "__main__":
    main()
