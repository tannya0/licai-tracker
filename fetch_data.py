import json
import os
import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime

# 整理后的 21 个理财产品代码库
TARGET_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

DATA_FILE = "data.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

def fetch_boc_published_nav():
    """
    抓取中行金融市场理财净值披露专栏数据
    涵盖中行每日发布的自营及代销净值表格
    """
    scraped_records = {}
    
    # 中行代销理财与自营理财净值汇总基础URL
    base_urls = [
        "https://www.bankofchina.com/sourcedb/srfd6_2024/index.html",
        "https://www.bankofchina.com/sourcedb/srfd6/index.html"
    ]
    
    for url in base_urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=12)
            resp.encoding = 'utf-8'
            if resp.status_code != 200:
                continue
                
            soup = BeautifulSoup(resp.text, "html.parser")
            table = soup.find("table")
            if not table:
                continue
                
            rows = table.find_all("tr")
            for row in rows[1:]:
                cols = [c.get_text(strip=True) for c in row.find_all("td")]
                if len(cols) >= 4:
                    code = cols[0].upper()
                    if code in TARGET_CODES:
                        name = cols[1]
                        try:
                            nav = float(cols[2])
                            accum_nav = float(cols[3]) if len(cols) > 3 and cols[3] else nav
                            # 提取日期 (YYYY-MM-DD)
                            date_raw = cols[-1] if len(cols) >= 5 else datetime.now().strftime("%Y-%m-%d")
                            date_match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", date_raw)
                            date_str = date_match.group(0).replace("/", "-") if date_match else datetime.now().strftime("%Y-%m-%d")
                            
                            scraped_records[code] = {
                                "code": code,
                                "name": name,
                                "date": date_str,
                                "nav": nav,
                                "accum_nav": accum_nav
                            }
                        except ValueError:
                            continue
        except Exception as e:
            print(f"请求 {url} 时出错: {e}")

    return list(scraped_records.values())

def update_store():
    # 1. 读取本地历史数据
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except Exception:
                history = []
    else:
        history = []

    # 2. 抓取最新数据
    today_items = fetch_boc_published_nav()
    
    # 3. 按照 (date + code) 唯一键增量去重
    existing_map = {f"{item['date']}_{item['code']}": idx for idx, item in enumerate(history)}
    
    for item in today_items:
        key = f"{item['date']}_{item['code']}"
        if key in existing_map:
            # 刷新最新抓取的值
            history[existing_map[key]] = item
        else:
            history.append(item)
            
    # 按日期递增排序
    history.sort(key=lambda x: (x["date"], x["code"]))
    
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
        
    print(f"数据处理完毕。当前数据库记录总数: {len(history)} 条。")

if __name__ == "__main__":
    update_store()
