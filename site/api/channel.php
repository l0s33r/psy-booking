<?php
declare(strict_types=1);
require __DIR__ . '/_boot.php';

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    send_json(405, ['error' => 'method']);
}

// Never contact Telegram during a page request or expose arbitrary metadata.
try {
    $feed = json_decode(meta('public_channel_v1', '{}'), true, 8, JSON_THROW_ON_ERROR);
    $posts = [];
    if (($feed['updated'] ?? 0) > time() - 86400) {
        foreach (array_slice($feed['posts'] ?? [], 0, 3) as $post) {
            if (preg_match('/^[1-9][0-9]{0,9}$/D', $post['id'] ?? '') &&
                is_string($post['text'] ?? null) && is_string($post['date'] ?? null)) {
                $posts[] = ['id' => $post['id'], 'date' => $post['date'], 'text' => $post['text']];
            }
        }
    }
    send_json(200, ['posts' => $posts]);
} catch (Throwable $e) {
    send_json(503, ['posts' => []]);
}
