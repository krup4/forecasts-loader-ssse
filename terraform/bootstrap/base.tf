resource "yandex_vpc_network" "default" {
  name   = "default"
  labels = var.common-labels
}

resource "yandex_vpc_subnet" "default" {
  for_each = {
    "ru-central1-a" = "10.1.0.0/16"
    "ru-central1-b" = "10.2.0.0/16"
    "ru-central1-d" = "10.4.0.0/16"
    "ru-central1-e" = "10.5.0.0/16"
  }
  name           = "default-${each.key}"
  v4_cidr_blocks = ["${each.value}"]
  zone           = each.key
  network_id     = yandex_vpc_network.default.id
  route_table_id = yandex_vpc_route_table.default_route_table.id
  labels         = var.common-labels
}

resource "yandex_vpc_gateway" "nat_gateway" {
  folder_id = data.yandex_client_config.client.folder_id
  name      = "nat-gateway"
  shared_egress_gateway {}
}

resource "yandex_vpc_route_table" "default_route_table" {
  folder_id  = data.yandex_client_config.client.folder_id
  name       = "default-route-table"
  network_id = yandex_vpc_network.default.id

  static_route {
    destination_prefix = "0.0.0.0/0"
    gateway_id         = yandex_vpc_gateway.nat_gateway.id
  }
}
