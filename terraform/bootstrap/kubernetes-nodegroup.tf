resource "yandex_kubernetes_node_group" "standard" {
  allocation_policy {
    location {
      zone = yandex_vpc_subnet.default["ru-central1-d"].zone
    }
  }
  cluster_id = yandex_kubernetes_cluster.cluster.id
  deploy_policy {
    max_expansion   = 3
    max_unavailable = 0
  }
  instance_template {
    platform_id = "standard-v3"
    resources {
      memory        = 4
      cores         = 2
      core_fraction = 100
    }
    boot_disk {
      size = 93
      type = "network-hdd"
    }
    network_interface {
      nat        = true # TODO: Разобраться с NAT gateway
      subnet_ids = [yandex_vpc_subnet.default["ru-central1-d"].id]
    }
    metadata = {
      enable-oslogin = "true"
    }
  }
  workload_identity_federation {
    enabled = true
  }
  scale_policy {
    auto_scale {
      initial = 1
      min     = 1
      max     = 4
    }
  }
}
