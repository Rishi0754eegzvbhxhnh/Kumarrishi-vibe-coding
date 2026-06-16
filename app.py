from flask import Flask, render_template, jsonify, request
import feedparser
from bs4 import BeautifulSoup
import time
import requests
import re
import os

app = Flask(__name__)

# In-memory cache
CACHE_TTL = 600  # 10 minutes cache TTL
feed_cache = {
    "data": None,
    "last_fetched": 0
}

FEED_URL = "https://docs.cloud.google.com/feeds/bigquery-release-notes.xml"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

def clean_html_content(content):
    """
    Cleans up HTML content, fixing relative links if any, and formats it nicely.
    """
    if not content:
        return ""
    soup = BeautifulSoup(content, 'html.parser')
    
    # Ensure all links open in a new tab
    for link in soup.find_all('a'):
        link['target'] = '_blank'
        link['rel'] = 'noopener noreferrer'
        # Convert relative links to absolute if necessary (Google Cloud docs are usually absolute, but just in case)
        href = link.get('href', '')
        if href.startswith('/'):
            link['href'] = 'https://cloud.google.com' + href
            
    return str(soup)

def extract_text_snippet(html_content, max_length=150):
    """
    Extracts a plain text snippet from HTML for use in tweets.
    """
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, 'html.parser')
    text = soup.get_text(separator=' ').strip()
    # Replace multiple spaces with a single space
    text = re.sub(r'\s+', ' ', text)
    if len(text) <= max_length:
        return text
    return text[:max_length].rsplit(' ', 1)[0] + '...'

def fetch_and_parse_feed():
    try:
        # Fetch RSS Feed with timeout
        headers = {"User-Agent": USER_AGENT}
        response = requests.get(FEED_URL, headers=headers, timeout=10)
        response.raise_for_status()
        
        # Parse RSS Feed content using feedparser
        feed = feedparser.parse(response.content)
        
        parsed_notes = []
        
        for entry_idx, entry in enumerate(feed.entries):
            date_str = entry.title  # Date title, e.g. "June 15, 2026"
            updated_date = getattr(entry, 'updated', '')
            
            # The summary contains the HTML content with release note sections
            summary_html = entry.summary
            soup = BeautifulSoup(summary_html, 'html.parser')
            
            current_type = "Feature"  # default type
            current_html_parts = []
            
            # Traversal of children to split by <h3> which delineates individual update entries
            for child in soup.contents:
                if child.name == 'h3':
                    # Save previous item if exists
                    if current_html_parts:
                        raw_html = "".join(str(c) for c in current_html_parts).strip()
                        cleaned_html = clean_html_content(raw_html)
                        text_snippet = extract_text_snippet(raw_html)
                        
                        parsed_notes.append({
                            'date': date_str,
                            'updated': updated_date,
                            'type': current_type,
                            'content': cleaned_html,
                            'snippet': text_snippet,
                            'id': f"entry-{entry_idx}-note-{len(parsed_notes)}"
                        })
                        current_html_parts = []
                    current_type = child.get_text().strip()
                else:
                    current_html_parts.append(child)
                    
            # Save the final item for this entry
            if current_html_parts:
                raw_html = "".join(str(c) for c in current_html_parts).strip()
                cleaned_html = clean_html_content(raw_html)
                text_snippet = extract_text_snippet(raw_html)
                
                parsed_notes.append({
                    'date': date_str,
                    'updated': updated_date,
                    'type': current_type,
                    'content': cleaned_html,
                    'snippet': text_snippet,
                    'id': f"entry-{entry_idx}-note-{len(parsed_notes)}"
                })
                
        return parsed_notes, None
    except Exception as e:
        return None, str(e)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/notes')
def get_notes():
    force_refresh = request.args.get('force', 'false').lower() == 'true'
    now = time.time()
    
    # Check cache validity
    if not force_refresh and feed_cache["data"] is not None and (now - feed_cache["last_fetched"] < CACHE_TTL):
        return jsonify({
            "notes": feed_cache["data"],
            "source": "cache",
            "last_fetched": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(feed_cache["last_fetched"]))
        })
        
    # Fetch fresh notes
    notes, error = fetch_and_parse_feed()
    if error:
        # If fetch fails, fallback to cache if available
        if feed_cache["data"] is not None:
            return jsonify({
                "notes": feed_cache["data"],
                "source": "cache_fallback",
                "error": f"Failed to refresh feed: {error}. Displaying cached data.",
                "last_fetched": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(feed_cache["last_fetched"]))
            })
        return jsonify({"error": f"Failed to fetch release notes: {error}"}), 500
        
    # Update cache
    feed_cache["data"] = notes
    feed_cache["last_fetched"] = now
    
    return jsonify({
        "notes": notes,
        "source": "network",
        "last_fetched": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))
    })

if __name__ == '__main__':
    # Bind to localhost
    app.run(debug=True, host='127.0.0.1', port=5000)
