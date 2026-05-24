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
  labels         = var.common-labels
}
