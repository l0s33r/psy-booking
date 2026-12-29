<?php
declare(strict_types=1);
require __DIR__ . '/_boot.php';

const TYPES = ['jpg'=>'image/jpeg', 'png'=>'image/png', 'webp'=>'image/webp',
    'mp3'=>'audio/mpeg', 'ogg'=>'audio/ogg', 'm4a'=>'audio/mp4', 'mp4'=>'video/mp4'];

function stream_attachment(string $file): void {
    $folder = dirname(cfg('DB_PATH', __DIR__ . '/../../tg_psy/bookings.db'));
    $path = $folder . '/channel-media/' . $file;
    $stream = is_link($path) ? false : @fopen($path, 'rb');
    if (!$stream) send_json(404, ['error'=>'missing']);
    $size = fstat($stream)['size'];
    $start = 0;
    $end = $size - 1;
    header('Accept-Ranges: bytes');
    if (isset($_SERVER['HTTP_RANGE'])) {
        if (preg_match('/^bytes=(\d*)-(\d*)$/D', $_SERVER['HTTP_RANGE'], $m) && $m[1].$m[2] !== '') {
            $start = $m[1] === '' ? max(0, $size - (int)$m[2]) : (int)$m[1];
            if ($m[1] !== '' && $m[2] !== '') $end = min($end, (int)$m[2]);
        } else {
            $start = $size;
        }
        if ($start > $end) {
            header("Content-Range: bytes */$size");
            send_json(416, ['error'=>'range']);
        }
        http_response_code(206);
        header("Content-Range: bytes $start-$end/$size");
    }
    header('Content-Type: ' . TYPES[pathinfo($file, PATHINFO_EXTENSION)]);
    header('Content-Length: ' . ($end - $start + 1));
    header('X-Content-Type-Options: nosniff');
    header('Cache-Control: private, max-age=600');
    if ($_SERVER['REQUEST_METHOD'] === 'GET') {
        fseek($stream, $start);
        while (!feof($stream) && ftell($stream) <= $end && !connection_aborted()) {
            $chunk = fread($stream, min(65536, $end - ftell($stream) + 1));
            if ($chunk === false || $chunk === '') break;
            echo $chunk;
        }
    }
    exit;
}

if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET', 'HEAD'], true)) {
    send_json(405, ['error'=>'method']);
}

// Only files in the current public snapshot can be requested.
try {
    $feed = json_decode(meta('public_channel_v1', '{}'), true, 8, JSON_THROW_ON_ERROR);
    $posts = [];
    if (($feed['updated'] ?? 0) > time() - 86400) {
        foreach (array_slice($feed['posts'] ?? [], 0, 3) as $post) {
            if (!preg_match('/^[1-9][0-9]{0,9}$/D', $post['id'] ?? '') ||
                !is_string($post['text'] ?? null) || !is_string($post['date'] ?? null)) continue;
            $media = [];
            foreach (array_slice($post['media'] ?? [], 0, 10) as $item) {
                $kind = $item['kind'] ?? '';
                if (!in_array($kind, ['photo','voice','round','video'], true)) continue;
                $remote = $item['remote'] ?? '';
                if (preg_match('~^https://cdn[0-9]+\.(?:cdn-telegram\.org|telesco\.pe)/file/[a-zA-Z0-9_.%+=/?&\~-]{1,2048}$~D', $remote)) {
                    $media[] = ['kind'=>$kind, 'remote'=>$remote];
                    continue;
                }
                $file = $item['file'] ?? '';
                if (!preg_match('/^[a-f0-9]{64}\.([a-z0-9]+)$/D', $file, $match) ||
                    !isset(TYPES[$match[1]])) continue;
                if (($_GET['file'] ?? null) === $file) stream_attachment($file);
                $media[] = ['kind'=>$item['kind'], 'file'=>$file];
            }
            $posts[] = ['id'=>$post['id'], 'date'=>$post['date'], 'text'=>$post['text'],
                        'media'=>$media, 'incomplete'=>!empty($post['incomplete'])];
        }
    }
    if (isset($_GET['file'])) send_json(404, ['error'=>'missing']);
    send_json(200, ['posts'=>$posts]);
} catch (Throwable $e) {
    send_json(503, ['posts'=>[]]);
}
