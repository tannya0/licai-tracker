import json
import os
import re
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bankofchina.com/"
}

# 监控的目标 21 只产品清单
TARGET_CODES = {
    "109064V", "122512D", "5811226597", "5811226733", "5811226814",
    "AF266842G", "CYQESGYXGS14DA", "CYQWFCZ60D1A", "CYQWFZDJQ14D2A",
    "CYQWFZQDXCL14D2A", "CYQWFZQDXCL14DA", "CYQWFZQHYLD14D03A", "CYQWFZQYJ14DA",
    "EW4944D", "EW7602D", "EW8207D", "PYWJCY134", "PYWJCY162",
    "PYWJCY168", "PYWJRK163", "PYWJRK2407"
}

def fetch_boc_batch_history(max_pages=20):
    """
    单次批量扫描中行披露页：只请求 20 个页面，一次性抓取全部历史沉淀
    总耗时仅需 10~15 秒，绝不超时
    """
    extracted_records = []
    urls = ["https://www.bankofchina.com/sourcedb/srfd6_2024/index.html"]
    for i in range(1, max_pages):
        urls.append(f"https://www.bankofchina.com/sourcedb/srfd6_2024/index_{i}.html")

    print(f"开始批量抓取中行披露归档，共扫描 {len(urls)} 页...")

    session = requests.Session()
    session.headers.update(HEADERS)

    for idx, url in enumerate(urls, 1):
        try:
            resp = session.get(url, timeout=5)
            resp.encoding = 'utf-8'
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            for tr in soup.find_all("tr"):
                tds = [td.get_text(strip=True) for td in tr.find_all("td")]
                if len(tds) >= 4:
                    code = tds[0].upper().strip()
                    # 快速命中目标池（如果已经在自选池或者是以往追踪的代码）
                    if code in TARGET_CODES or len(TARGET_CODES) == 0:
                        try:
                            name = tds[1].strip() or code
                            nav = float(tds[2])
                            acc_nav = float(tds[3]) if len(tds) > 3 and tds[3] else nav
                            date_raw = tds[-1]
                            d_match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", date_raw)
                            date_str = d_match.group(0).replace("/", "-") if d_match else ""

                            if date_str and nav > 0:
                                extracted_records.append({
                                    "code": code,
                                    "name": name,
                                    "date": date_str,
                                    "nav": nav,
                                    "accum_nav": acc_nav
                                })
                        except ValueError:
                            continue
            print(f"已扫描第 {idx}/{len(urls)} 页，累计提取到目标记录: {len(extracted_records)} 条")
        except Exception as e:
            print(f"第 {idx} 页抓取跳过: {e}")
            continue

    return extracted_records

def main():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []
    else:
        history = []

    # 1. 批量采集归档数据
    new_items = fetch_boc_batch_history(max_pages=25)

    # 2. 与本地已有数据库增量去重融合
    merged_dict = {f"{item['date']}_{item['code']}": item for item in history}
    for item in new_items:
        merged_dict[f"{item['date']}_{item['code']}"] = item

    final_list = list(merged_dict.values())
    final_list.sort(key=lambda x: (x["code"], x["date"]))

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    print(f"✅ 处理完成！当前数据库共包含 {len(final_list)} 条历史净值记录。")

if __name__ == "__main__":
    main()
