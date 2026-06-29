data "yandex_vpc_network" "default" {
  name = "default"
}

data "yandex_vpc_subnet" "default" {
  for_each = {
    "ru-central1-a" = "10.1.0.0/16"
    "ru-central1-b" = "10.2.0.0/16"
    "ru-central1-d" = "10.4.0.0/16"
    "ru-central1-e" = "10.5.0.0/16"
  }
  name = "default-${each.key}"
}

data "yandex_vpc_security_group" "nat-instance-sg" {
  name = "nat-instance-sg"
}
