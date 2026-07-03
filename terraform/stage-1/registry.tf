data "yandex_container_registry" "container-registry" {
  name      = "container-registry"
  folder_id = data.yandex_client_config.client.folder_id
}

output "container-registry-url" {
  description = "Container registry URL"
  value       = "cr.yandex/${data.yandex_container_registry.container-registry.registry_id}"
}
