data "yandex_kubernetes_cluster" "cluster" {
  name = var.project-name
}

data "yandex_iam_workload_identity_oidc_federation" "kubernetes" {
  name = "kubernetes"
}

output "kubernetes_external_ip" {
  description = "External IP for Kubernetes master"
  value       = data.yandex_kubernetes_cluster.cluster.master[0].external_v4_endpoint
}
