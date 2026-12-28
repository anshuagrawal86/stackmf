
import os
import json
import datetime
from flask import Flask, send_from_directory, request, jsonify, render_template_string, redirect
try:
    from google.cloud import storage
    storage_client = storage.Client()
    # Use the project ID from the environment or fallback
    project_id = os.environ.get('GOOGLE_CLOUD_PROJECT', 'serviceapartments')
    bucket_name = f"{project_id}-stackmf-data"
    bucket = storage_client.bucket(bucket_name)
except Exception as e:
    bucket = None
    print(f"GCS Init Error: {e}")

def load_json(filename):
    if bucket:
        try:
            blob = bucket.blob(filename)
            if blob.exists():
                return json.loads(blob.download_as_text())
        except Exception as e:
            print(f"GCS Load Error: {e}")
    # Local fallback
    local_path = os.path.join(os.path.dirname(__file__), filename)
    if os.path.exists(local_path):
        with open(local_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def save_json(filename, data):
    if bucket:
        try:
            blob = bucket.blob(filename)
            blob.upload_from_string(json.dumps(data, indent=2), content_type='application/json')
            return
        except Exception as e:
            print(f"GCS Save Error: {e}")
    # Local fallback
    local_path = os.path.join(os.path.dirname(__file__), filename)
    with open(local_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)

LEADS_FILE = 'leads.json'
HITS_FILE = 'hits.json'

app = Flask(__name__, static_folder='.', static_url_path='')

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import urllib.request
import urllib.parse

def send_lead_email(name, email_addr, company, service, message):
    url = 'https://api.web3forms.com/submit'
    payload = {
        "access_key": "c10c9d80-f30c-4553-b82f-525d9e82874f",
        "name": name,
        "email": email_addr,
        "subject": f"New StackMF Lead: {name} from {company}",
        "message": f"Service Interest: {service}\n\nMessage:\n{message}",

        "from_name": "StackMF Website"
    }
    data = json.dumps(payload).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Origin': 'https://stackmf.com',
        'Referer': 'https://stackmf.com/'
    }
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            res = json.loads(response.read().decode())
            print(f"Web3Forms response: {res}")
    except Exception as e:
        print(f"Failed to send email via Web3Forms: {e}")

import gzip
import io

@app.before_request
def enforce_canonical_domain():
    """Consolidates domain authority by 301 redirecting www.stackmf.com to https://stackmf.com."""
    host = request.headers.get('Host', request.host).lower()
    if host.startswith('www.'):
        if request.path.startswith('/google') and request.path.endswith('.html'):
            return None
        clean_path = request.path
        if request.query_string:
            clean_path += '?' + request.query_string.decode('utf-8')
        return redirect(f"https://stackmf.com{clean_path}", code=301)

@app.after_request
def optimize_response(response):
    """Applies gzip compression and smart cache headers for faster Core Web Vitals and crawl efficiency."""
    if request.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    elif response.status_code == 200 and response.headers.get('Cache-Control') in (None, '', 'no-cache'):
        if request.path in ('/sitemap.xml', '/robots.txt', '/llms.txt', '/llms-full.txt'):
            response.headers['Cache-Control'] = 'public, max-age=1800'
        elif response.mimetype == 'text/html':
            response.headers['Cache-Control'] = 'public, max-age=3600'

    accept_encoding = request.headers.get('Accept-Encoding', '')
    compressible = response.mimetype in (
        'text/html', 'text/plain', 'application/xml', 'text/xml', 'application/json', 'text/css', 'application/javascript'
    )
    if (
        compressible
        and 'gzip' in accept_encoding.lower()
        and 'Content-Encoding' not in response.headers
        and 200 <= response.status_code < 300
        and response.status_code != 206
    ):
        # Flask's send_from_directory sets direct_passthrough=True; disable it so get_data() can compress the payload.
        if response.direct_passthrough:
            response.direct_passthrough = False
        body = response.get_data()
        if len(body) > 500:
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=6) as gz:
                gz.write(body)
            compressed = buf.getvalue()
            response.set_data(compressed)
            response.headers['Content-Encoding'] = 'gzip'
            response.headers['Content-Length'] = len(compressed)
            response.headers.pop('Accept-Ranges', None)
            vary = response.headers.get('Vary')
            response.headers['Vary'] = f"{vary}, Accept-Encoding" if vary and 'Accept-Encoding' not in vary else 'Accept-Encoding'
    return response

import threading
import urllib.request
import datetime

EU_COUNTRIES = {'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE'}

def get_country_and_increment(ip, headers):
    try:
        user_agent = headers.get('User-Agent', '').lower()
        bot_keywords = ['bot', 'crawl', 'spider', 'slurp', 'yandex', 'headless', 'lighthouse', 'google', 'bing', 'ahrefs', 'semrush', 'python-requests', 'curl', 'wget']
        if any(keyword in user_agent for keyword in bot_keywords):
            return  # Skip counting this bot hit
            
        country = headers.get('CF-IPCountry') or headers.get('X-Country-Code') or headers.get('X-Appengine-Country') or headers.get('CloudFront-Viewer-Country')
        
        if not country and ip:
            ip = ip.split(',')[0].strip()
            try:
                url = f"http://ip-api.com/json/{ip}?fields=countryCode"
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=3) as response:
                    data = json.loads(response.read().decode())
                    if data.get('countryCode'):
                        country = data['countryCode']
            except Exception:
                pass
                
        country = country or 'Unknown'
        country = country.upper()
        if country in EU_COUNTRIES:
            country = 'EU'
            
        now = datetime.datetime.utcnow()
        month_key = now.strftime("%Y-%m")
        
        hits = load_json(HITS_FILE) or {"total_hits": 0, "months": {}}
                
        if "months" not in hits:
            hits["months"] = {}
        if month_key not in hits["months"]:
            hits["months"][month_key] = {"total": 0, "countries": {}}
            
        hits["total_hits"] = hits.get("total_hits", 0) + 1
        hits["months"][month_key]["total"] += 1
        hits["months"][month_key]["countries"][country] = hits["months"][month_key]["countries"].get(country, 0) + 1
        
        save_json(HITS_FILE, hits)
            
    except Exception:
        pass

def increment_hit():
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    headers_dict = dict(request.headers)
    # Run in background thread to avoid slowing down page load
    threading.Thread(target=get_country_and_increment, args=(ip, headers_dict)).start()

@app.route('/')
def home():
    """Serves the primary StackMF enterprise platform."""
    increment_hit()
    return send_from_directory('.', 'index.html')

@app.route('/robots.txt')
def robots():
    """Serves robots.txt with bot & GEO permissions."""
    return send_from_directory('.', 'robots.txt', mimetype='text/plain')

@app.route('/sitemap.xml')
def sitemap():
    """Serves search engine sitemap."""
    return send_from_directory('.', 'sitemap.xml', mimetype='application/xml')

@app.route('/legal')
def legal_redirect():
    """301 redirect to canonical legal.html."""
    return redirect('/legal.html', code=301)

@app.route('/legal.html')
def legal():
    """Serves statutory legal, IP compliance, and nominative fair use documentation."""
    return send_from_directory('.', 'legal.html')

@app.route('/broadcom-replacement')
def broadcom_replacement_redirect():
    """301 redirect to canonical broadcom-replacement.html."""
    return redirect('/broadcom-replacement.html', code=301)

@app.route('/broadcom-replacement.html')
def broadcom_replacement():
    """Serves the dedicated Broadcom Mainframe Tool Migration & Replacement landing page."""
    increment_hit()
    return send_from_directory('.', 'broadcom-replacement.html')

@app.route('/google<token>.html')
def serve_google_verification(token):
    """Serves Google Search Console HTML verification file."""
    return send_from_directory('.', f'google{token}.html', mimetype='text/html; charset=utf-8')

@app.route('/<filename>.txt')
def serve_txt(filename):
    """Serves root text files like llms.txt, robots.txt, IndexNow verification keys."""
    return send_from_directory('.', f'{filename}.txt', mimetype='text/plain; charset=utf-8')

@app.route('/blog')
def blog_redirect():
    """301 redirect /blog to canonical /blog/."""
    return redirect('/blog/', code=301)

@app.route('/blog/')
def blog_index():
    """Serves the Mainframe Engineering Knowledge Base Index."""
    increment_hit()
    return send_from_directory('blog', 'index.html')

@app.route('/blog/resolving-abend-s0c7-data-exception-cobol.html')
@app.route('/blog/resolving-abend-s0c7-data-exception-cobol')
def legacy_soc7_redirect():
    """301 Permanent Redirect to canonical S0C7 runbook."""
    return redirect('/blog/soc7-data-exception-cobol-packed-decimal.html', code=301)

@app.route('/blog/<path:slug>')
def blog_post(slug):
    """Serves individual blog articles, 301 redirecting extensionless requests to canonical .html URLs."""
    if not slug.endswith('.html') and not slug.endswith('.json'):
        candidate = f"{slug}.html"
        if os.path.exists(os.path.join(os.path.dirname(__file__), 'blog', candidate)):
            return redirect(f"/blog/{candidate}", code=301)
    if slug.endswith('.html'):
        increment_hit()
    return send_from_directory('blog', slug)

@app.route('/healthz')
def healthz():
    """Google Cloud Run healthcheck endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "stackmf",
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
    }), 200

@app.route('/api/contact', methods=['POST'])
def submit_contact():
    """Handles enterprise consultation bookings and lead captures."""
    try:
        data = request.get_json(silent=True) or request.form.to_dict()
        name = data.get('name', '').strip()
        email = data.get('email', '').strip()
        company = data.get('company', '').strip()
        service = data.get('service', 'General Inquiry').strip()
        message = data.get('message', '').strip()

        if not name or not email:
            return jsonify({"success": False, "error": "Name and email are required"}), 400

        lead_entry = {
            "name": name,
            "email": email,
            "company": company,
            "service": service,
            "message": message,
            "created_at": datetime.datetime.utcnow().isoformat() + "Z",
            "ip_address": request.headers.get('X-Forwarded-For', request.remote_addr)
        }

        # Persist lead entry safely using GCS/Local
        leads = load_json(LEADS_FILE) or []
        leads.append(lead_entry)
        save_json(LEADS_FILE, leads)
        
        send_lead_email(name, email, company, service, message)

        return jsonify({
            "success": True,
            "message": "Consultation request recorded. A principal architect will respond within 4 hours."
        }), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/broadcom-savings', methods=['POST'])
def calculate_savings():
    """Programmatic API for calculating Broadcom license replacement savings."""
    try:
        payload = request.get_json(silent=True) or {}
        annual_spend = float(payload.get('annualSpend', 850000))
        tools = payload.get('tools', ['ca7', 'endevor', 'filemaster'])

        weight_map = {
            'ca7': 0.22,
            'endevor': 0.18,
            'filemaster': 0.08,
            'sysview': 0.12,
            'datacom': 0.15,
            'netmaster': 0.08
        }

        tool_weights = sum(weight_map.get(t.lower(), 0.0) for t in tools)
        savings_fraction = min(0.70, max(0.25, tool_weights * 0.95))
        annual_savings = round(annual_spend * savings_fraction)
        three_year_savings = annual_savings * 3

        return jsonify({
            "annualSpend": annual_spend,
            "selectedTools": tools,
            "savingsPercentage": round(savings_fraction * 100),
            "estimatedAnnualSavings": annual_savings,
            "estimatedThreeYearSavings": three_year_savings,
            "paybackMonths": "4 - 7 Months"
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/stats_hidden_1234')
def view_stats():
    """Hidden endpoint to view organic hits."""
    hits = load_json(HITS_FILE) or {"total_hits": 0, "months": {}}
    
    now = datetime.datetime.utcnow()
    current_month_key = now.strftime("%Y-%m")
    
    if now.month == 1:
        past_month = 12
        past_year = now.year - 1
    else:
        past_month = now.month - 1
        past_year = now.year
    past_month_key = f"{past_year}-{past_month:02d}"
    
    return jsonify({
        "total_hits": hits.get("total_hits", 0),
        "current_month": hits.get("months", {}).get(current_month_key, {"total": 0, "countries": {}}),
        "past_month": hits.get("months", {}).get(past_month_key, {"total": 0, "countries": {}})
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=False)
