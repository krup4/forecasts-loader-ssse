resource "yandex_kubernetes_cluster" "cluster" {
  name      = var.project-name
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
  master {
    version           = "1.33"
    etcd_cluster_size = 1
    public_ip         = true
    master_location {
      zone = "ru-central1-d"
    }
    master_logging {
      enabled                    = false
      kube_apiserver_enabled     = false
      cluster_autoscaler_enabled = false
      events_enabled             = false
      audit_enabled              = false
    }
    maintenance_policy {
      auto_upgrade = true
      maintenance_window {
        duration   = "24h"
        start_time = "00:00"
      }
    }
    scale_policy {
      auto_scale {
        min_resource_preset_id = "s-c2-m8"
      }
    }
  }
  network_id               = yandex_vpc_network.default.id
  node_ipv4_cidr_mask_size = 24
  node_service_account_id  = yandex_iam_service_account.k8s-node-group.id
  release_channel          = "REGULAR"
  service_account_id       = yandex_iam_service_account.k8s-cluster.id
  workload_identity_federation {
    enabled = true
  }
  depends_on = [yandex_vpc_subnet.default]
}

resource "yandex_iam_service_account" "k8s-node-group" {
  name      = "k8s-node-group"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
}

resource "yandex_iam_service_account" "k8s-cluster" {
  name      = "k8s-cluster"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
}

resource "yandex_container_registry_iam_binding" "puller" {
  registry_id = yandex_container_registry.container-registry.id
  role        = "container-registry.images.puller"

  members = [
    "serviceAccount:${yandex_iam_service_account.k8s-node-group.service_account_id}",
  ]
}

resource "yandex_resourcemanager_folder_iam_member" "container-registry-images-puller" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "container-registry.images.puller"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-node-group.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "container-registry-images-pusher" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "container-registry.images.pusher"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-node-group.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "logging-writer" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "logging.writer"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-cluster.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "k8s-clusters-agent" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "k8s.clusters.agent"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-cluster.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "vpc-publicAdmin" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "vpc.publicAdmin"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-cluster.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "load-balancer-admin" {
  folder_id = yandex_iam_service_account.k8s-node-group.folder_id
  role      = "load-balancer.admin"
  member    = "serviceAccount:${yandex_iam_service_account.k8s-cluster.service_account_id}"
}

resource "yandex_iam_workload_identity_oidc_federation" "kubernetes" {
  name      = "kubernetes"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
  audiences = [yandex_kubernetes_cluster.cluster.workload_identity_federation[0].issuer]
  issuer    = yandex_kubernetes_cluster.cluster.workload_identity_federation[0].issuer
  jwks_url  = yandex_kubernetes_cluster.cluster.workload_identity_federation[0].jwks_uri
}
