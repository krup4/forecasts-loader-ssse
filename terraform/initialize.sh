#!/bin/sh -e

# =============================================================================
# Скрипт инициализации Terraform-инфраструктуры в Yandex Cloud
# =============================================================================
#
# Данный скрипт выполняет следующие шаги:
#
# 1. ЗАГРУЗКА КОНФИГУРАЦИИ
#    - Подключает файл config.rc с общими параметрами окружения
#    - Подключает библиотеку common.sh с вспомогательными функциями
#    - Находит нужный профиль Yandex Cloud
#
# 2. ПОИСК ИЛИ СОЗДАНИЕ S3-БАКЕТА ДЛЯ TF STATE
#    - Ищет существующий S3-бакет по метке TF_STATE_LABEL
#    - Если бакет не найден, генерирует случайное имя и создаёт новый бакет:
#      * Максимальный размер бакета: 50 ГБ
#      * Теги: TF_STATE_LABEL=true
#      * При ошибке AlreadyExists автоматически генерирует новое имя (до 10 попыток)
#    - Обновляет имя бакета в файлах main.tf для стадий bootstrap и stage-1
#
# 3. СОЗДАНИЕ SERVICE ACCOUNT
#    - Проверяет существование service account с именем TF_STATE_ACCOUNT
#    - Если account не существует, создаёт его
#    - Получает ID созданного/существующего service account
#
# 4. НАЗНАЧЕНИЕ ПРАВ ДОСТУПА
#    - Добавляет service account права на чтение и запись в S3-бакет
#
# 5. ГЕНЕРАЦИЯ КЛЮЧЕЙ ДОСТУПА
#    - Создаёт access key для service account
#    - Сохраняет ключи в файл .terraform.creds в формате AWS-compatible credentials
#      для использования Terraform при работе с S3 backend
#
# =============================================================================

# Читаем общие параметры
. "$(dirname "$0")/config.rc"

# Общие библиотеки
. "$(dirname "$0")/lib/common.sh"

echo "Use YC profile: ${YC_PROFILE}"

# Ищем S3-бакет для хранения состояния terraform-а
BUCKET="$(get_bucket_by_label "${TF_STATE_LABEL}")"

# Если S3-бакета нет, то создаём новый
if [ -z "$BUCKET" ]; then
    BUCKET_MAX_SIZE=53687091200  # 50 ГБ в байтах
    
    # Функция для создания бакета с автоматической ретрай при AlreadyExists
    create_bucket_with_retry() {
        local max_size="${1:-$BUCKET_MAX_SIZE}"
        local attempt=1
        
        while true; do
            # Генерируем случайную часть имени (6 символов из букв и цифр)
            local random_suffix=$(cat /dev/urandom | base64 | tr -dc 'a-z0-9' | head -c 6)
            BUCKET="${TF_STATE_PREFIX}-${random_suffix}"
            
            # Пытаемся создать бакет и сохраняем вывод
            local create_result="$(yc storage bucket create \
                --profile "${YC_PROFILE}" \
                --name "$BUCKET" \
                --tags "${TF_STATE_LABEL}=true" \
                --max-size "$max_size" 2>&1 || echo ERROR)"
            
            if (echo "${create_result}" | grep -q "AlreadyExists"); then
                echo "Бакет ${BUCKET} уже существует. Генерируем новое имя..." >&2
            elif (echo "${create_result}" | grep -q "ERROR"); then
                echo "Ошибка при создании бакета: $BUCKET" >&2
                echo "$create_result" >&2
                return 1
            else
                echo "${BUCKET}"
                return 0
            fi
            
            attempt=$((attempt + 1))
            
            if [ "$attempt" -gt 10 ]; then
                echo "Извините, не удалось создать бакет после 10 попыток" >&2
                rm -f "/tmp/yc_create_$$.out"
                return 1
            fi
        done
    }

    BUCKET="$(create_bucket_with_retry "${BUCKET_MAX_SIZE}")"
fi

echo "S3-bucket: ${BUCKET}"

# Обновляем имя бакета в main.tf
for state in bootstrap stage-1; do
    F="$(dirname "$0")/${state}/main.tf"
    sed "s/\(bucket.*=\).*\"[^\"]*\"/\\1 \"${BUCKET}\"/" < "${F}" > "${F}~"
    mv "${F}~" "${F}"
done



# Создаём service-account $TF_STATE_ACCOUNT, если его нет
SERVICE_ACCOUNT_NAME="${TF_STATE_ACCOUNT}"
EXISTING_SA="$(yc iam service-account list --profile "${YC_PROFILE}" --jq '.[].name' | grep -F "${SERVICE_ACCOUNT_NAME}" || echo "")"

if [ -z "$EXISTING_SA" ]; then
    yc iam service-account create \
        --profile "${YC_PROFILE}" \
        --name "${SERVICE_ACCOUNT_NAME}"
    echo "Создан service-account: ${SERVICE_ACCOUNT_NAME}"
else
    echo "Service-account уже существует: ${SERVICE_ACCOUNT_NAME}"
fi

# Добавляем права на бакет
SERVICE_ACCOUNT_ID="$(yc iam service-account get --profile "${YC_PROFILE}" --name "${SERVICE_ACCOUNT_NAME}" --jq .id)"
yc storage bucket update "${BUCKET}" --profile "${YC_PROFILE}" \
    --grants "grantee-id=${SERVICE_ACCOUNT_ID},grant-type=grant-type-account,permission=permission-read" \
    --grants "grantee-id=${SERVICE_ACCOUNT_ID},grant-type=grant-type-account,permission=permission-write" > /dev/null

# Создаём ключ
SERVICE_ACCOUNT_KEY=$(yc iam access-key create --profile "${YC_PROFILE}" --service-account-name "${SERVICE_ACCOUNT_NAME}" --format json)
AWS_ACCESS_KEY_ID=$(echo "${SERVICE_ACCOUNT_KEY}" | jq -r .access_key.key_id)
AWS_SECRET_ACCESS_KEY=$(echo "${SERVICE_ACCOUNT_KEY}" | jq -r .secret)

cat > "$(dirname "$0")/.terraform.creds" << EOF
[default]
aws_access_key_id=${AWS_ACCESS_KEY_ID}
aws_secret_access_key=${AWS_SECRET_ACCESS_KEY}
EOF
