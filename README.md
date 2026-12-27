# GameHub100

Сборник мини-игр в одном веб-приложении (`index.html`), упакованный в Android APK.

## Игры
- **Block Blast** — головоломка 8×8 с комбо и монетами.
- **MiniCraft 3D** — песочница из кубов на Three.js (джойстик, свайп-камера, разрушение/установка блоков).
- **Brawl Arena 3D** — арена сверху на Three.js: волны ботов, ульта, аптечки и кристаллы.
- **Бизнес-Симулятор Майнера** — видеокарты, температура, электричество, курс и события.

Монеты, рекорды и улучшения сохраняются в `localStorage`. Звуки и текстуры генерируются кодом (Web Audio API / процедурно).

## Структура
- `index.html` — всё приложение (хаб, реестр `GAMES`, 4 игры).
- `three.min.js` — локальный резерв Three.js 0.160.0 (если CDN недоступен).
- `android/` — Gradle-проект-обёртка (WebView, грузит `index.html` из assets).
- `.github/workflows/build-apk.yml` — сборка `GameHub100.apk` в GitHub Actions и публикация в релиз `latest-apk`.

## Сборка APK
Автоматически при пуше в `main` или `arena/**`. Прямая ссылка на последнюю сборку:
https://github.com/artkot958-sys/ggggggggggggggggg8874/releases/download/latest-apk/GameHub100.apk

Локально: скопировать `index.html` и `three.min.js` в `android/app/src/main/assets/`, затем `cd android && gradle assembleRelease`.
