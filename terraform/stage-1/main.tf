terraform {
  # https://yandex.cloud/ru/docs/tutorials/infrastructure-management/terraform-state-storage
  # https://developer.hashicorp.com/terraform/language/backend/s3
  backend "s3" {
    endpoints = {
      s3 = "https://storage.yandexcloud.net"
    }
    bucket                   = "terraform-state-ds-2607-5eurjn"
    key                      = "stage-1/terraform.tfstate"
    region                   = "ru-central1"
    shared_credentials_files = ["../.terraform.creds"]

    use_lockfile = true

    skip_region_validation      = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true # Необходимая опция Terraform для версии 1.6.1 и старше.
    skip_s3_checksum            = true # Необходимая опция при описании бэкенда для Terraform версии 1.6.3 и старше.
  }

  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.13"
    }
  }
}

provider "yandex" {
  zone      = "ru-central1-d"
  token     = data.external.config.result.yc_token
  folder_id = data.external.config.result.yc_folder_id
  cloud_id  = data.external.config.result.yc_cloud_id
}

provider "kubernetes" {
  cluster_ca_certificate = data.yandex_kubernetes_cluster.cluster.master[0].cluster_ca_certificate
  host                   = data.yandex_kubernetes_cluster.cluster.master[0].external_v4_endpoint
  token                  = data.external.config.result.yc_token
}

provider "helm" {
  kubernetes {
    cluster_ca_certificate = data.yandex_kubernetes_cluster.cluster.master[0].cluster_ca_certificate
    host                   = data.yandex_kubernetes_cluster.cluster.master[0].external_v4_endpoint
    token                  = data.external.config.result.yc_token
  }
}

data "external" "config" {
  program = ["sh", "${path.module}/../lib/data-config.sh"]
}

data "yandex_client_config" "client" {}
