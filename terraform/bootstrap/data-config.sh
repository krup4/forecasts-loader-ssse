#!/bin/sh -e

# Читаем общие параметры
. "$(dirname "$0")/../config.rc"

# Общие библиотеки
. "$(dirname "$0")/../lib/common.sh"

# Собираем необходимые для подключения параметры
YC_TOKEN=$(yc iam create-token --profile "${YC_PROFILE}")
YC_CLOUD_ID=$(yc config get cloud-id --profile "${YC_PROFILE}")
YC_FOLDER_ID=$(yc config get folder-id --profile "${YC_PROFILE}")

jq -n \
 	--arg yc_token "${YC_TOKEN}" \
 	--arg yc_cloud_id "${YC_CLOUD_ID}" \
 	--arg yc_folder_id "${YC_FOLDER_ID}" \
 '{
 	"yc_token": $yc_token,
 	"yc_cloud_id": $yc_cloud_id,
 	"yc_folder_id": $yc_folder_id
 }'
