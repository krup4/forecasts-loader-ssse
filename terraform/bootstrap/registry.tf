resource "yandex_container_registry" "container-registry" {
  name      = "container-registry"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
}

