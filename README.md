# Yandex Cloud Sample

Пример развертывания инфраструктуры в Yandex Cloud с использованием Terraform и CI/CD через SourceCraft.

## Состав репозитория

### Terraform конфигурация

Тerraform конфигурации для создания инфраструктуры в Yandex Cloud расположены в директории `terraform/`.

#### Этапы развертывания

- **bootstrap** - Базовая инфраструктура:
  - VPC сеть и подсети
  - NAT Gateway
  - Таблицы маршрутизации
  - Kubernetes кластер
  - Группы узлов
  - Container Registry

- **stage-1** - Дополнительные ресурсы:
  - Настройки Kubernetes
  - SourceCraft интеграция
  - Другие сервисы

#### Использование

1. Настройте Yandex Cloud CLI: https://yandex.cloud/ru/docs/cli/quickstart
1. Запустите Скопируйте файл `terraform/initialize.sh`
2. Перейдите в директорию этапа: `cd terraform/bootstrap`
3. Инициализируйте Terraform: `terraform init`
4. Примените конфигурацию: `terraform apply`

### Пример приложения

В директории `application/` находится минимальное Go приложение для демонстрации CI/CD pipelines.

#### Сборка и развертывание

При коммите в репозиторий, SourceCraft CI автоматически:

1. Получает IAM токен для аутентификации в Yandex Cloud
2. Собирает Docker образ приложения
3. Публикует образ в Container Registry
4. Собирает Helm чарт
5. Публикует Helm чарт
6. Развертывает приложение в Kubernetes кластер (только для master ветки)

#### CI/CD конфигурация

Конфигурация CI/CD пайплайна находится в файле `.sourcecraft/ci.yaml`.

### Helm чарт

Helm чарт для развертывания приложения расположен в `application/helm/application/`.

#### Использование

```bash
# Установка чарта
helm install application ./application/helm/application/

# Обновление релиза
helm upgrade application ./application/helm/application/
```

## Требования

- Terraform 1.6+
- Docker
- Helm 3
- Yandex Cloud CLI (для настройки учетных данных)
- Доступ к Yandex Cloud аккаунту с правами на создание ресурсов

## Структура репозитория

```
├── .sourcecraft/
│   └── ci.yaml           # CI/CD конфигурация SourceCraft
├── application/
│   ├── Dockerfile        # Docker файл для приложения
│   ├── Makefile          # Команды для сборки
│   ├── app/              # Исходный код Go приложения
│   └── helm/             # Helm чарт для развертывания
├── example/
│   └── gwin/             # Примеры конфигураций
└── terraform/
    ├── bootstrap/        # Базовая инфраструктура
    ├── stage-1/          # Дополнительные ресурсы
    └── lib/              # Общие функции и скрипты
```

## Быстрый старт

1. **Настройка Terraform**:
   ```bash
   cd terraform
   ./initialize.sh

   cd bootstrap
   terraform init
   terraform plan --out tfplan
   terraform apply tfplan
   ```

2. **Настройка CI/CD**:
   - Убедитесь, что в SourceCraft настроено сервисное подключение к Yandex Cloud
   - При коммите в master ветку запускается полный пайплайн включая деплой

3. **Ручная сборка приложения**:
   ```bash
   cd application
   make build
   ```
