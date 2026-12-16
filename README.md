# ЛР № 3. Многосервисный учёт оборудования

Клиент обращается к gateway на localhost:8000. Gateway передаёт запросы catalog на http://catalog:8000, а catalog читает и меняет записи PostgreSQL на db:5432. Docker Compose предоставляет внутренние DNS-имена сервисов. Наружу опубликован только порт gateway на loopback. Именованный том pgdata хранит данные PostgreSQL между пересозданиями контейнеров.

## Запуск

В корне проекта скопируйте .env.example в .env и задайте собственный локальный пароль. Переменные PG* передаются в catalog отдельно, поэтому кодировать пароль в URL подключения не требуется.

```sh
cp .env.example .env
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail=40 catalog gateway
```

build собирает Python-образы. up запускает контейнеры, сеть и том. depends_on ожидает прохождения healthcheck зависимостей. ports привязывает gateway только к локальному компьютеру. Для другого локального порта задайте GATEWAY_PORT в .env. Для просмотра конфигурации без вывода секретов используйте config --quiet.

## Проверка

```sh
curl -i http://127.0.0.1:8000/healthz
curl -i http://127.0.0.1:8000/api/status
curl -i http://127.0.0.1:8000/api/items
curl -i -H 'Content-Type: application/json' -d '{"name":"Проектор","quantity":3}' http://127.0.0.1:8000/api/items
# Подставьте id из ответа POST.
curl -i -X PATCH -H 'Content-Type: application/json' -d '{"quantity":7}' http://127.0.0.1:8000/api/items/1
curl -i -X PATCH -H 'Content-Type: application/json' -d '{"quantity":1}' http://127.0.0.1:8000/api/items/2147483647
curl -i -H 'Content-Type: application/json' -d '{"name":"Камера","quantity":-1}' http://127.0.0.1:8000/api/items
curl -i 'http://127.0.0.1:8000/api/items?min_quantity=5'
curl -i 'http://127.0.0.1:8000/api/items?min_quantity=-1'
docker compose exec -T gateway python -c "import urllib.request; print(urllib.request.urlopen('http://catalog:8000/items').status)"
docker compose stop catalog
curl -i http://127.0.0.1:8000/api/items
curl -i http://127.0.0.1:8000/api/status
docker compose logs --tail=20 gateway
docker compose start catalog
docker compose up -d --wait
curl -i http://127.0.0.1:8000/api/items
docker compose down
docker compose up -d --wait
curl -i http://127.0.0.1:8000/api/items
```

Успешные POST и PATCH дают 201 и 200. Неизвестный ID возвращает 404, отрицательное количество или фильтр — 422. Фильтр выполняет SQL с параметром. При недоступности catalog gateway возвращает 503, а при неожиданном серверном ответе — 502. /healthz gateway проверяет только его процесс, /api/status проверяет также запрос к catalog и таблице PostgreSQL. После down/up количество созданной позиции должно остаться равным 7. Ключ -v при проверке тома не используется.
