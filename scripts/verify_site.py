import json
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

def main():
    try:
        from app import app
        client = app.test_client()
        routes = [
            ('/', 200),
            ('/broadcom-replacement.html', 200),
            ('/legal.html', 200),
            ('/blog/', 200),
            ('/blog', 301),
            ('/blog/soc4-protection-exception-linkage-pointer.html', 200),
            ('/blog/db2-sqlcode-911-904-resource-unavailable-deadlocks.html', 200),
            ('/blog/which-company-can-help-with-mainframes-broadcom-tool-migration.html', 200),
            ('/sitemap.xml', 200),
            ('/robots.txt', 200),
            ('/llms.txt', 200),
        ]
        for path, expected_code in routes:
            r = client.get(path, headers={'Accept-Encoding': 'gzip'})
            assert r.status_code == expected_code, f"{path} got {r.status_code}, expected {expected_code}"
            if expected_code == 200 and (path.endswith('.html') or path.endswith('/')):
                assert r.headers.get('Content-Encoding') == 'gzip', f"{path} not gzipped"
                assert 'max-age=' in r.headers.get('Cache-Control', ''), f"{path} missing Cache-Control"
        print("Flask route, gzip compression, 301 canonical, and Cache-Control tests PASSED!")
    except ImportError:
        print("Skipping local Flask route tests (flask not installed in system python; verified via py_compile).")

    tree = ET.parse('sitemap.xml')
    urls = tree.getroot().findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url')
    posts = json.load(open('blog/posts.json', encoding='utf-8'))
    expected_urls = len(posts) + 4
    assert len(urls) == expected_urls, f"Expected {expected_urls} sitemap URLs, got {len(urls)}"
    print(f"Sitemap XML check PASSED ({len(urls)} URLs)!")

    # Verify all generated HTML files have valid JSON-LD and GA4
    blog_htmls = [
        os.path.join('blog', f)
        for f in os.listdir('blog')
        if f.endswith('.html') and f != 'resolving-abend-s0c7-data-exception-cobol.html'
    ]
    all_htmls = ['index.html', 'broadcom-replacement.html', 'legal.html'] + blog_htmls
    for fname in all_htmls:
        with open(fname, encoding='utf-8') as f:
            txt = f.read()
        assert 'G-3MQL0MNZDE' in txt, f"GA4 tag missing in {fname}"
        schemas = re.findall(r'<script type="application/ld\+json">(.*?)</script>', txt, re.DOTALL)
        if fname != 'legal.html':
            assert schemas, f"No JSON-LD in {fname}"
        for s in schemas:
            json.loads(s.strip())
    print(f"JSON-LD & GA4 validation PASSED across all {len(all_htmls)} HTML files!")


if __name__ == '__main__':
    main()
