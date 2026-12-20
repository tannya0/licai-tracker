import json
import os
import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime

DATA_FILE = "data.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

# 初始默认自选标的（首次加载时赠送的 21 只产品代码）
DEFAULT_SEEDS = [
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
]

def fetch_all_boc_nav():
    """
    全量深度扫描中行代销与自营披露页（扫描 40 页，涵盖上千只中行理财）
    """
    scraped_records = {}
    pages = ["https://www.bankofchina.com/sourcedb/srfd6_2024/index.html"]
    for i in range(1, 40):
        pages.append(f"https://www.bankofchina.com/sourcedb/srfd6_2024/index_{i}.html")
    
    print(f"开始抓取中行全量理财底库，共 {len(pages)} 页...")
    
    for url in pages:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=8)
            resp.encoding = 'utf-8'
            if resp.status_code != 200:
                continue
                
            soup = BeautifulSoup(resp.text, "html.parser")
            all_rows = soup.find_all("tr")
            
            for row in all_rows:
                cols = [c.get_text(strip=True) for c in row.find_all("td")]
                if len(cols) >= 4:
                    code = cols[0].upper().strip()
                    # 过滤掉非理财代码的表头行
                    if len(code) < 3 or code in ["产品代码", "CODE"]:
                        continue
                        
                    name = cols[1].strip() if cols[1] else code
                    try:
                        nav = float(cols[2])
                        accum_nav = float(cols[3]) if len(cols) > 3 and cols[3] else nav
                        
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
        except Exception:
            continue

    return list(scraped_records.values())

def update_store():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except Exception:
                history = []
    else:
        history = []

    today_items = fetch_all_boc_nav()
    print(f"本次从中行官网抓取到底库产品数量: {len(today_items)} 个")

    # 增量去重更新
    existing_map = {f"{item['date']}_{item['code']}": idx for idx, item in enumerate(history)}
    for item in today_items:
        key = f"{item['date']}_{item['code']}"
        if key in existing_map:
            history[existing_map[key]] = item
        else:
            history.append(item)
            
    history.sort(key=lambda x: (x["date"], x["code"]))
    
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
        
    print(f"数据全部更新完成，目前数据库累计记录: {len(history)} 条。")

if __name__ == "__main__":
    update_store()
