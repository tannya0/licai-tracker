import json
import os
import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime

TARGET_CODES = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

TARGET_SET = set(TARGET_CODES)
DATA_FILE = "data.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

def fetch_boc_published_nav():
    scraped_records = {}
    
    # 中行代销及自营每日披露地址（含分页）
    pages = ["https://www.bankofchina.com/sourcedb/srfd6_2024/index.html"]
    for i in range(1, 35):
        pages.append(f"https://www.bankofchina.com/sourcedb/srfd6_2024/index_{i}.html")
    
    print(f"开始抓取中行披露页面，共 {len(pages)} 页...")
    
    for url in pages:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=8)
            resp.encoding = 'utf-8'
            if resp.status_code != 200:
                continue
                
            soup = BeautifulSoup(resp.text, "html.parser")
            # 穿透所有嵌套表格，直接遍历页面上所有的 tr 行
            all_rows = soup.find_all("tr")
            
            for row in all_rows:
                cols = [c.get_text(strip=True) for c in row.find_all("td")]
                if len(cols) >= 4:
                    code = cols[0].upper().strip()
                    if code in TARGET_SET:
                        name = cols[1].strip() if cols[1] else code
                        try:
                            nav = float(cols[2])
                            accum_nav = float(cols[3]) if len(cols) > 3 and cols[3] else nav
                            
                            # 提取时间
                            date_raw = cols[-1] if len(cols) >= 5 else datetime.now().strftime("%Y-%m-%d")
                            date_match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", date_raw)
                            date_str = date_match.group(0).replace("/", "-") if date_match else datetime.now().strftime("%Y-%m-%d")
                            
                            # 存入字典
                            scraped_records[code] = {
                                "code": code,
                                "name": name,
                                "date": date_str,
                                "nav": nav,
                                "accum_nav": accum_nav
                            }
                            print(f"✅ 成功抓取: {code} | 净值: {nav} | 日期: {date_str}")
                        except ValueError:
                            continue
        except Exception as e:
            continue

    return list(scraped_records.values())

def update_store():
    # 1. 读取旧数据
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except Exception:
                history = []
    else:
        history = []

    # 2. 获取抓取到的新数据
    today_items = fetch_boc_published_nav()
    print(f"本次共成功匹配到 {len(today_items)} 个目标产品")

    # 3. 增量更新与去重（按 日期_产品代码 为唯一主键）
    existing_map = {f"{item['date']}_{item['code']}": idx for idx, item in enumerate(history)}
    for item in today_items:
        key = f"{item['date']}_{item['code']}"
        if key in existing_map:
            history[existing_map[key]] = item
        else:
            history.append(item)
            
    history.sort(key=lambda x: (x["date"], x["code"]))
    
    # 4. 写入文件
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
        
    print(f"data.json 已更新完毕，当前总记录数: {len(history)}")

if __name__ == "__main__":
    update_store()
