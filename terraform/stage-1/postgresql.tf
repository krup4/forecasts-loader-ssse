resource "random_password" "historical-data" {
  length           = 16
  special          = false
}

resource "yandex_mdb_postgresql_cluster_v2" "weather" {
  name        = "weather"
  environment = "PRODUCTION"
  network_id  = data.yandex_vpc_network.default.network_id
  labels      = var.common-labels
  folder_id   = data.yandex_client_config.client.folder_id

  config {
    version = 18
    access = {
      data_lens = true
      web_sql   = true
    }
    resources {
      disk_size          = 16
      disk_type_id       = "network-ssd"
      resource_preset_id = "s4a-c2-m8"
    }
  }
  hosts = {
    "host1d" = {
      zone      = data.yandex_vpc_subnet.default["ru-central1-d"].zone
      subnet_id = data.yandex_vpc_subnet.default["ru-central1-d"].subnet_id
    }
  }
}

resource "kubernetes_namespace_v1" "historical-data" {
  metadata {
    labels = var.common-labels
    name   = "historical-data"
  }
}

locals {
  postgresql-dsn = "host=${join(",", [for host in yandex_mdb_postgresql_cluster_v2.weather.hosts : host.fqdn])} port=6432 sslmode=require dbname=${yandex_mdb_postgresql_database.weather.name} user=${yandex_mdb_postgresql_user.historical-data.name} password=${yandex_mdb_postgresql_user.historical-data.password} target_session_attrs=read-write"
  postgresql-url = "postgresql://${urlencode(yandex_mdb_postgresql_user.historical-data.name)}:${urlencode(yandex_mdb_postgresql_user.historical-data.password)}@${join(",", [for host in yandex_mdb_postgresql_cluster_v2.weather.hosts : host.fqdn])}:6432/${urlencode(yandex_mdb_postgresql_database.weather.name)}?sslmode=require&target_session_attrs=read-write"
}

resource "kubernetes_secret_v1" "historical-data" {
  metadata {
    name      = "historical-data"
    namespace = kubernetes_namespace_v1.historical-data.id
    labels    = var.common-labels
  }

  data = {
    hosts = join(",", [for host in yandex_mdb_postgresql_cluster_v2.weather.hosts : host.fqdn])
    username = yandex_mdb_postgresql_user.historical-data.name
    password = random_password.historical-data.result
    dsn      = local.postgresql-dsn
    url      = local.postgresql-url
  }
}

resource "yandex_mdb_postgresql_database" "weather" {
  cluster_id = yandex_mdb_postgresql_cluster_v2.weather.id
  name       = "weather"
  owner      = yandex_mdb_postgresql_user.historical-data.name
  lc_collate = "en_US.UTF-8"
  lc_type    = "en_US.UTF-8"
}

resource "yandex_mdb_postgresql_user" "historical-data" {
  cluster_id = yandex_mdb_postgresql_cluster_v2.weather.id
  name       = "historical-data"
  password   = random_password.historical-data.result
}

output "postgresql-dsn" {
  description = "DNS for PostgreSQL database"
  value       = nonsensitive(local.postgresql-dsn)
}

output "postgresql-url" {
  description = "URL for PostgreSQL database"
  value       = nonsensitive(local.postgresql-url)
}
