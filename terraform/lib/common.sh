#!/bin/sh -e

export YC_CLI_INITIALIZATION_SILENCE=true

# функция для получения профиля с федерацией по YC_FEDERATION_ID
get_federation_profile() {
	target_federation_id="${YC_FEDERATION_ID:-}"
	
	if [ -z "$target_federation_id" ]; then
		echo "Error: YC_FEDERATION_ID не установлен" >&2
		return 1
	fi
	
	# yc config profile list выводит профили в одной строке, разделённые пробелами/запятыми
	for profile_name in $(yc config profile list); do
		# пропускаем пустые значения и суффиксы типа "ACTIVE", "#cloud-id"
		case "$profile_name" in
			ACTIVE) continue ;;
			"" ) continue ;;
		esac
		
		federation_id=$(yc config get federation-id --profile "$profile_name" 2>/dev/null) || continue
		
		if [ "$federation_id" = "$target_federation_id" ]; then
			echo "$profile_name"
			return 0
		fi
	done
	
	echo "Error: не могу найти yc профиль с federation-id равным ${YC_FEDERATION_ID}"
	return 1
}

# функция для поиска бакета по метке terraform-state-ds-2607
get_bucket_by_label() {
	local profile="${YC_PROFILE:-default}"
	local label_name="${1}"

	# Получить список всех бакетов
	bucket_names=$(yc storage bucket list --profile "$profile" --jq ".[].name")
	
	for bucket_name in $bucket_names; do
		# Получить полные данные о бакете
		label=$(yc storage bucket get --profile "$profile" "$bucket_name" --full --jq ".tags[] | select(.key == \"$label_name\")")
		
		if [ ! -z "$label" ]; then
			echo "$bucket_name"
			return 0
		fi
	done
	
	echo ""
	return 0
}

# Ищем имя профиля
YC_PROFILE="$(get_federation_profile)"
