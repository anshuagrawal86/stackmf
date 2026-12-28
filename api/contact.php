<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    http_response_code(405);
    header('Allow: POST');
    echo json_encode(['success' => false, 'error' => 'Method not allowed']);
    exit;
}

$rawBody = file_get_contents('php://input');
$data = json_decode($rawBody ?: '', true);
if (!is_array($data) || empty($data)) {
    $data = $_POST;
}

$getField = static function (array $src, string $key, string $default = ''): string {
    $val = $src[$key] ?? $default;
    return is_scalar($val) ? trim((string)$val) : $default;
};

$name = $getField($data, 'name');
$email = $getField($data, 'email');
$company = $getField($data, 'company');
$service = $getField($data, 'service', 'General Inquiry');
$message = $getField($data, 'message');

if ($name === '' || $email === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Valid name and email are required']);
    exit;
}

$safeName = str_replace(["\r", "\n", "\0"], ' ', $name);
$safeEmail = str_replace(["\r", "\n", "\0"], '', $email);
$safeCompany = str_replace(["\r", "\n", "\0"], ' ', $company);
$safeService = str_replace(["\r", "\n", "\0"], ' ', $service);
$safeMessage = str_replace(["\r\n", "\r", "\0"], ["\n", "\n", ''], $message);
$ipAddress = substr((string)($_SERVER['HTTP_X_FORWARDED_FOR'] ?? ($_SERVER['REMOTE_ADDR'] ?? '')), 0, 128);

$leadEntry = [
    'name' => $safeName,
    'email' => $safeEmail,
    'company' => $safeCompany,
    'service' => $safeService,
    'message' => $safeMessage,
    'created_at' => gmdate('Y-m-d\TH:i:s\Z'),
    'ip_address' => $ipAddress,
];

// Persist lead locally in protected /data/leads.json
$saved = false;
$dataDir = dirname(__DIR__) . DIRECTORY_SEPARATOR . 'data';
if (!is_dir($dataDir)) {
    @mkdir($dataDir, 0750, true);
}
$htaccessPath = $dataDir . DIRECTORY_SEPARATOR . '.htaccess';
if (!file_exists($htaccessPath)) {
    @file_put_contents(
        $htaccessPath,
        "<IfModule mod_authz_core.c>\n  Require all denied\n</IfModule>\n<IfModule !mod_authz_core.c>\n  Order allow,deny\n  Deny from all\n</IfModule>\n"
    );
}

$leadsPath = $dataDir . DIRECTORY_SEPARATOR . 'leads.json';
$fp = @fopen($leadsPath, 'c+');
if ($fp) {
    if (flock($fp, LOCK_EX)) {
        rewind($fp);
        $contents = stream_get_contents($fp);
        $leads = json_decode($contents ?: '[]', true);
        if (!is_array($leads)) {
            $leads = [];
        }
        $leads[] = $leadEntry;
        $encodedLeads = json_encode($leads, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
        if (is_string($encodedLeads)) {
            ftruncate($fp, 0);
            rewind($fp);
            $written = fwrite($fp, $encodedLeads);
            fflush($fp);
            if ($written !== false && $written === strlen($encodedLeads)) {
                $saved = true;
            }
        }
        flock($fp, LOCK_UN);
    }
    fclose($fp);
}

// Dispatch notification email to contact@stackmf.com
$subject = "New StackMF Lead: {$safeName}" . ($safeCompany !== '' ? " from {$safeCompany}" : '');
$emailText = "Name: {$safeName}\nEmail: {$safeEmail}\nCompany: {$safeCompany}\nService Interest: {$safeService}\n\nMessage:\n{$safeMessage}\n";
$dispatched = false;

if (function_exists('curl_init')) {
    $payload = json_encode([
        'access_key' => 'c10c9d80-f30c-4553-b82f-525d9e82874f',
        'name' => $safeName,
        'email' => $safeEmail,
        'subject' => $subject,
        'message' => $emailText,
        'from_name' => 'StackMF Website',
    ], JSON_INVALID_UTF8_SUBSTITUTE);

    if (is_string($payload)) {
        $ch = curl_init('https://api.web3forms.com/submit');
        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => $payload,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 5,
            CURLOPT_TIMEOUT => 10,
            CURLOPT_SSL_VERIFYPEER => true,
            CURLOPT_HTTPHEADER => [
                'Content-Type: application/json',
                'Accept: application/json',
                'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Origin: https://stackmf.com',
                'Referer: https://stackmf.com/',
            ],
        ]);
        $responseBody = curl_exec($ch);
        $httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        if ($httpCode >= 200 && $httpCode < 300 && is_string($responseBody)) {
            $decoded = json_decode($responseBody, true);
            if (!empty($decoded['success'])) {
                $dispatched = true;
            }
        }
    }
}

if (!$dispatched) {
    $mailSubject = preg_match('/[^\x20-\x7E]/', $subject) ? '=?UTF-8?B?' . base64_encode($subject) . '?=' : $subject;
    $headers = implode("\r\n", [
        'From: StackMF Website <noreply@stackmf.com>',
        "Reply-To: {$safeEmail}",
        'MIME-Version: 1.0',
        'X-Mailer: PHP/' . phpversion(),
        'Content-Type: text/plain; charset=UTF-8',
    ]);
    $dispatched = @mail('contact@stackmf.com', $mailSubject, $emailText, $headers);
}

if (!$saved && !$dispatched) {
    http_response_code(500);
    echo json_encode([
        'success' => false,
        'error' => 'Unable to process your request right now. Please try again or email contact@stackmf.com directly.',
    ]);
    exit;
}

echo json_encode([
    'success' => true,
    'message' => 'Consultation request recorded. A principal architect will respond within 4 hours.',
]);
