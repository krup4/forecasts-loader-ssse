data "yandex_kubernetes_cluster" "cluster" {
  name = var.project-name
}

data "yandex_iam_workload_identity_oidc_federation" "kubernetes" {
  name = "kubernetes"
}
