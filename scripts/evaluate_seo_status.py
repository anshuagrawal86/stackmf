import json, time, base64, urllib.request, urllib.parse, datetime, sys
from Cryptodome.PublicKey import RSA
from Cryptodome.Signature import pkcs1_15
from Cryptodome.Hash import SHA256

sys.stdout.reconfigure(encoding='utf-8')

KEY_FILE = r'C:\Users\Anshu\Downloads\serviceapartments-8c9df8c38105.json'
with open(KEY_FILE) as f:
    key_data = json.load(f)

header = {'alg': 'RS256', 'typ': 'JWT'}
now = int(time.time())
claims = {
    'iss': key_data['client_email'],
    'scope': 'https://www.googleapis.com/auth/webmasters.readonly',
    'aud': 'https://oauth2.googleapis.com/token',
    'exp': now + 3600,
    'iat': now
}

def b64url(data):
    return base64.urlsafe_b64encode(data).decode('utf-8').rstrip('=')

header_b64 = b64url(json.dumps(header).encode('utf-8'))
claims_b64 = b64url(json.dumps(claims).encode('utf-8'))
signing_input = f'{header_b64}.{claims_b64}'.encode('utf-8')

key = RSA.import_key(key_data['private_key'])
h = SHA256.new(signing_input)
sig = pkcs1_15.new(key).sign(h)
jwt_token = f'{header_b64}.{claims_b64}.{b64url(sig)}'

data = urllib.parse.urlencode({
    'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
    'assertion': jwt_token
}).encode('utf-8')

req = urllib.request.Request('https://oauth2.googleapis.com/token', data=data)
with urllib.request.urlopen(req) as resp:
    token = json.loads(resp.read().decode('utf-8'))['access_token']

site_url = 'sc-domain:stackmf.com'
end_date = datetime.date.today().strftime('%Y-%m-%d')
start_date_28 = (datetime.date.today() - datetime.timedelta(days=28)).strftime('%Y-%m-%d')

def gsc_query(payload):
    req = urllib.request.Request(
        f'https://searchconsole.googleapis.com/webmasters/v3/sites/{urllib.parse.quote(site_url, safe="")}/searchAnalytics/query',
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token}
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode('utf-8')).get('rows', [])

print(f'=== SEARCH ANALYTICS LAST 28 DAYS ({start_date_28} to {end_date}) BY QUERY (TOP 50 BY IMPS) ===')
rows = gsc_query({'startDate': start_date_28, 'endDate': end_date, 'dimensions': ['query'], 'rowLimit': 500})
rows_sorted = sorted(rows, key=lambda x: (x.get('clicks', 0), x.get('impressions', 0)), reverse=True)
total_c = sum(r.get('clicks', 0) for r in rows)
total_i = sum(r.get('impressions', 0) for r in rows)
print(f'28d Totals (top 500 queries): Clicks={total_c}, Impressions={total_i}, CTR={(total_c/total_i*100 if total_i else 0):.2f}%')
for row in sorted(rows, key=lambda x: x.get('impressions', 0), reverse=True)[:40]:
    print(f"  {row['keys'][0][:45]:<45} | Clicks: {row['clicks']:<3} | Imps: {row['impressions']:<5} | CTR: {row['ctr']*100:5.1f}% | Pos: {row['position']:4.1f}")

print(f'\n=== SEARCH ANALYTICS LAST 28 DAYS BY PAGE (TOP 40 BY IMPS) ===')
pages = gsc_query({'startDate': start_date_28, 'endDate': end_date, 'dimensions': ['page'], 'rowLimit': 200})
for row in sorted(pages, key=lambda x: x.get('impressions', 0), reverse=True)[:40]:
    slug = row['keys'][0].replace('https://stackmf.com', '')
    print(f"  {slug[:55]:<55} | Clicks: {row['clicks']:<3} | Imps: {row['impressions']:<5} | CTR: {row['ctr']*100:5.1f}% | Pos: {row['position']:4.1f}")

print('\n=== DAILY TREND (LAST 35 DAYS) ===')
start_35 = (datetime.date.today() - datetime.timedelta(days=35)).strftime('%Y-%m-%d')
dates = gsc_query({'startDate': start_35, 'endDate': end_date, 'dimensions': ['date'], 'rowLimit': 60})
for row in dates:
    print(f"  {row['keys'][0]} | Clicks: {row['clicks']:<3} | Imps: {row['impressions']:<5} | Pos: {row['position']:4.1f}")

print('\n=== ALL TIME TOTALS (2026-09-01 to today) BY PAGE COUNT ===')
all_pages = gsc_query({'startDate': '2026-09-01', 'endDate': end_date, 'dimensions': ['page'], 'rowLimit': 500})
print(f"Total unique pages with impressions: {len(all_pages)}")
print(f"All-time Clicks: {sum(r['clicks'] for r in all_pages)}, All-time Impressions: {sum(r['impressions'] for r in all_pages)}")

print('\n=== URL INSPECTIONS ===')
sample_urls = [
    'https://stackmf.com/',
    'https://stackmf.com/broadcom-replacement.html',
    'https://stackmf.com/blog/soc7-data-exception-cobol-packed-decimal.html',
    'https://stackmf.com/blog/which-company-can-help-with-mainframes-broadcom-tool-migration.html',
    'https://stackmf.com/blog/db2-sqlcode-911-904-resource-unavailable-deadlocks.html',
    'https://stackmf.com/blog/s322-s222-cpu-time-limit-batch-abends.html'
]
for u in sample_urls:
    inspect_req = urllib.request.Request(
        'https://searchconsole.googleapis.com/v1/urlInspection/index:inspect',
        data=json.dumps({'inspectionUrl': u, 'siteUrl': site_url}).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token}
    )
    try:
        with urllib.request.urlopen(inspect_req) as r:
            res = json.loads(r.read().decode('utf-8'))
            idx = res.get('inspectionResult', {}).get('indexStatusResult', {})
            print(f"URL: {u}")
            print(f"  Verdict: {idx.get('verdict')} | Coverage: {idx.get('coverageState')} | LastCrawl: {idx.get('lastCrawlTime')}")
    except Exception as e:
        print(f"URL {u} error: {e}")
