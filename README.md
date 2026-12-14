# AI Feedback Analyzer — анализ обратной связи клиентов

Интеллектуальный ассистент: по тексту обращения определяет категорию, тональность и
приоритет, предлагает шаблон ответа и сохраняет обращение в PostgreSQL. Классификатор
локальный (правила + весовые ключевые слова), внешние API и ключи не требуются.

Стек: Python 3.12, FastAPI, Uvicorn, psycopg 3, PostgreSQL 16, Docker Compose.

## Сервисы

| Сервис | Образ | Назначение | Порт |
|--------|-------|------------|------|
| api | ai-analys-api:latest (собственный Dockerfile) | веб-интерфейс и REST API, классификация | 8000:8000 |
| db | postgres:16-alpine | хранение обращений (таблица feedback), том pgdata | только внутри сети backend |
| probe | curlimages/curl:8.11.1 | разовая проверка http://api:8000 по имени сервиса, код завершения 0 | — |

## Инструменты

Docker Engine + Docker Compose v2, Git. Рекомендуется WSL 2 / Ubuntu.

## Настройка

    cp .env.example .env

Файл .env в репозиторий не добавляется. Используются только учебные значения.

## Сборка и запуск (из каталога репозитория)

    docker compose config --quiet
    docker compose build api
    docker compose up -d
    docker compose ps -a
    docker images | grep ai-analys

## Проверка с хоста

Браузер: http://localhost:8000/ , документация API: http://localhost:8000/docs

    curl -s http://localhost:8000/health
    curl -s -X POST http://localhost:8000/api/feedback -H 'Content-Type: application/json' \
      -d '{"text":"Списали деньги дважды за один заказ, верните средства срочно!"}'
    curl -s http://localhost:8000/api/stats

## Проверка взаимодействия сервисов

    docker compose logs probe
    docker inspect ai-analys-probe --format 'exit code: {{.State.ExitCode}}'
    docker compose exec api getent hosts db
    docker compose exec api python -c "from app import db; print(db.db_info())"
    docker compose exec db psql -U feedback -d feedback \
      -c "SELECT id, category, priority, left(text,40) AS text FROM feedback ORDER BY id;"

## Логи, остановка, повторный запуск

    docker compose logs api --tail=50
    docker compose stop api
    curl -i -m 5 http://localhost:8000/health
    docker compose start api
    curl -s http://localhost:8000/health

## Обновление приложения

    docker compose build api
    docker compose up -d api
    curl -s http://localhost:8000/health

## Полное повторное развёртывание

    docker compose down          # без -v: том pgdata и данные сохраняются
    docker compose up -d --build
    docker compose ps -a

## Эндпоинты

GET / — интерфейс; GET /health — версия и состояние БД; POST /api/analyze — классификация
без записи; POST /api/feedback — классификация и запись; GET /api/feedback — последние
обращения; GET /api/stats — агрегаты; GET /api/db-check — проверка связи api -> db.

## Источник кода

Приложение разработано самостоятельно для учебного проекта. Используются открытые
библиотеки FastAPI, Uvicorn, psycopg и официальные образы PostgreSQL и curlimages/curl.


## Особенности среды и воспроизведение

- Проект развёрнут в WSL 2 / Ubuntu 26.04 (Docker Engine 29.1.3, Docker Compose v5.5.1),
  демон управляется systemd.
- Зависимости Python устанавливаются через зеркало PyPI (pypi.tuna.tsinghua.edu.cn),
  так как прямое соединение с files.pythonhosted.org на этой сети обрывалось по таймауту.
  При быстрой сети можно вернуть --index-url https://pypi.org/simple в Dockerfile.
- Внешний порт настраивается переменной APP_PORT в .env (по умолчанию 8000).
- Файл .env не публикуется в репозиторий (см. .gitignore), используются только
  учебные значения из .env.example.
