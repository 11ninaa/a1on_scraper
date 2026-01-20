import requests
import html
import os
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup

BASE_URL = "https://a1on.mk/wp-json/wp/v2/posts"
CATEGORIES_URL = "https://a1on.mk/wp-json/wp/v2/categories"
CATEGORIES_DIR = "categories"
saved_ids = set()

if not os.path.exists(CATEGORIES_DIR):
    os.makedirs(CATEGORIES_DIR)

print("Checking for existing posts in categories...")
if os.path.exists(CATEGORIES_DIR):
    for filename in os.listdir(CATEGORIES_DIR):
        if filename.endswith(".jsonl"):
            with open(os.path.join(CATEGORIES_DIR, filename), "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        post_id = json.loads(line).get("id")
                        if post_id:
                            saved_ids.add(post_id)
                    except:
                        continue
    print(f"Loaded {len(saved_ids)} existing unique posts.")


def get_category_map():
    cat_map = {0: "Uncategorized"}
    try:
        r = requests.get(f"{CATEGORIES_URL}?per_page=100", timeout=30)
        r.raise_for_status()
        for cat in r.json():
            cat_map[cat['id']] = cat['name']
    except Exception as e:
        print(f"Could not fetch category names: {e}")
    return cat_map


category_map = get_category_map()


def clean_content(raw_html):
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")

    for embed in soup.find_all(['blockquote', 'figure', 'script']):
        embed.decompose()

    return " ".join(soup.get_text().split())


def save_to_category(post, category_name):
    safe_name = "".join([c for c in category_name if c.isalnum() or c in (' ', '_')]).rstrip()
    filename = os.path.join(CATEGORIES_DIR, f"{safe_name}.jsonl")
    with open(filename, "a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False, indent=4) + "\n")


def fetch_page(page):
    params = {'per_page': 100, 'page': page, '_embed': 1}
    try:
        r = requests.get(BASE_URL, params=params, timeout=30)
        r.raise_for_status()
        posts = r.json()
        for post in posts:
            post_id = post.get("id")
            if post_id in saved_ids:
                continue
            cat_ids = post.get("categories", [])
            cat_names = [category_map.get(cid, f"category_{cid}") for cid in cat_ids]
            if not cat_names:
                cat_names = ["Uncategorized"]
            post_data = {
                "id": post_id,
                "link": post.get("link"),
                "date": post.get("date"),
                "title": html.unescape(post.get("title", {}).get("rendered", "")),
                "author": post.get("_embedded", {}).get("author", [{}])[0].get("name", "Unknown"),
                "content": clean_content(post.get("content", {}).get("rendered", ""))
            }
            for name in cat_names:
                save_to_category(post_data, name)
            saved_ids.add(post_id)
        return True
    except Exception as e:
        print(f"Error on page {page}: {e}")
        return False


initial = requests.get(f"{BASE_URL}?per_page=100", timeout=30)
total_pages = int(initial.headers.get("X-WP-TotalPages", 1))
print(f"Total pages to fetch: {total_pages}")

with ThreadPoolExecutor(max_workers=5) as executor:
    futures = {executor.submit(fetch_page, p): p for p in range(1, total_pages + 1)}
    completed = 0
    for future in as_completed(futures):
        completed += 1
        page_num = futures[future]
        print(f"Progress: {completed}/{total_pages} pages done. Unique posts: {len(saved_ids)}")

print("Scraping finished successfully!")
