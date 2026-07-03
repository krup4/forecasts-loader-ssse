# Weather Data Service

HTTP-сервис для получения средних температур с метеорологических станций.

## Требования

- [Docker](https://docs.docker.com/get-docker/)
- [Docker Compose](https://docs.docker.com/compose/install/)

## Запуск

### Запуск с Docker Compose

Запустить сервис вместе с PostgreSQL:

```bash
docker compose up --build
```

Сервис будет доступен по адресу: http://localhost:8080

Данные PostgreSQL сохраняются в именованном volume `postgres_data` между перезапусками.

### Остановка

Остановить сервисы (данные сохраняются):

```bash
docker compose down
```

Остановить и удалить все данные:

```bash
docker compose down -v
```

## API

### `GET /health`

Проверка состояния сервиса.

**Ответ:**
```json
{"status": "ok"}
```

---

### `GET /api/avg-temperature`

Получить средние температуры по всем метеостанциям за указанную дату.

**Параметры запроса:**

| Параметр | Тип    | Обязательный | Описание                  |
|----------|--------|--------------|---------------------------|
| `date`   | string | Да           | Дата в формате `YYYY-MM-DD` |

**Пример запроса:**

```bash
curl "http://localhost:8080/api/avg-temperature?date=1960-01-01"
```

**Пример успешного ответа (`200 OK`):**
```json
{
  "date": "1960-01-01",
  "stations": [
    {
      "wmo_index": "20674",
      "name": "Диксон",
      "country": "Россия",
      "avg_temp": -31.9
    }
  ]
}
```

**Ответ при отсутствии данных (`200 OK`):**
```json
{
  "date": "1960-01-01",
  "stations": [],
  "message": "No data found for this date"
}
```

**Ответ при ошибке (`400 Bad Request`):**
```json
{
  "error": "Invalid date format. Use YYYY-MM-DD"
}
```

## Переменные окружения

| Переменная     | По умолчанию                                       | Описание             |
|----------------|----------------------------------------------------|----------------------|
| `DATABASE_URL` | `postgresql://postgres:postgres@localhost:5432/weather` | URL подключения к БД |
| `PORT`         | `8080`                                             | Порт HTTP-сервера    |
