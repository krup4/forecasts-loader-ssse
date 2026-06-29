resource "yandex_iam_service_account" "sourcecraft" {
  name      = "sourcecraft"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "sourcecraft-images-pusher" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "container-registry.images.pusher"
  member    = "serviceAccount:${yandex_iam_service_account.sourcecraft.service_account_id}"
}
