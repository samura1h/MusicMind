# Записує Client ID Spotify у .env і перезапускає сайт.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$id = (Read-Host "Вставте Client ID з developer.spotify.com/dashboard").Trim()
if ($id -notmatch '^[0-9a-f]{32}$') { Write-Host "Це не схоже на Client ID: має бути 32 символи (цифри й літери a-f)."; exit 1 }

$path = Join-Path $PSScriptRoot ".env"
$utf8 = New-Object System.Text.UTF8Encoding($false)
$text = [IO.File]::ReadAllText($path, $utf8) -replace '(?m)^SPOTIFY_CLIENT_ID=[^\r\n]*', "SPOTIFY_CLIENT_ID=$id"
[IO.File]::WriteAllText($path, $text, $utf8)

docker compose up -d
Write-Host "Готово. Відкрийте http://127.0.0.1:8080/settings і натисніть 'Підключити Spotify'."
