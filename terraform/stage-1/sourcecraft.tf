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

resource "yandex_kubernetes_cluster_iam_member" "sourcecraft-k8s-cluster-api-admin" {
  cluster_id = data.yandex_kubernetes_cluster.cluster.cluster_id
  role       = "k8s.cluster-api.admin"
  member     = "serviceAccount:${yandex_iam_service_account.sourcecraft.service_account_id}"
}

resource "yandex_kubernetes_cluster_iam_member" "sourcecraft-k8s-cluster-api-cluster-admin" {
  cluster_id = data.yandex_kubernetes_cluster.cluster.cluster_id
  role       = "k8s.cluster-api.cluster-admin"
  member     = "serviceAccount:${yandex_iam_service_account.sourcecraft.service_account_id}"
}

resource "yandex_kubernetes_cluster_iam_member" "sourcecraft-k8s-cluster-api-viewer" {
  cluster_id = data.yandex_kubernetes_cluster.cluster.cluster_id
  role       = "k8s.cluster-api.viewer"
  member     = "serviceAccount:${yandex_iam_service_account.sourcecraft.service_account_id}"
}

resource "yandex_kubernetes_cluster_iam_member" "sourcecraft-k8s-cluster-api-editor" {
  cluster_id = data.yandex_kubernetes_cluster.cluster.cluster_id
  role       = "k8s.cluster-api.editor"
  member     = "serviceAccount:${yandex_iam_service_account.sourcecraft.service_account_id}"
}
