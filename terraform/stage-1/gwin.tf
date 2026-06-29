resource "yandex_iam_service_account" "gwin" {
  name      = "gwin"
  labels    = var.common-labels
  folder_id = data.yandex_client_config.client.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "gwin-alb-editor" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "alb.editor"
  member    = "serviceAccount:${yandex_iam_service_account.gwin.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "gwin-vpc-public-admin" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "vpc.publicAdmin"
  member    = "serviceAccount:${yandex_iam_service_account.gwin.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "gwin-certificate-manager-editor" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "certificate-manager.editor"
  member    = "serviceAccount:${yandex_iam_service_account.gwin.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "gwin-compute-viewer" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "compute.viewer"
  member    = "serviceAccount:${yandex_iam_service_account.gwin.service_account_id}"
}

resource "yandex_resourcemanager_folder_iam_member" "gwin-k8s-viewer" {
  folder_id = data.yandex_client_config.client.folder_id
  role      = "k8s.viewer"
  member    = "serviceAccount:${yandex_iam_service_account.gwin.service_account_id}"
}

resource "helm_release" "gwin" {
  name             = "gwin"
  chart            = "oci://cr.yandex/yc-marketplace/yandex-cloud/gwin/gwin-chart"
  version          = "v1.4.0"
  namespace        = "gwin"
  create_namespace = true

  values = [yamlencode({
    controller = {
      folderId = data.yandex_client_config.client.folder_id
      ycServiceAccount = {
        workloadIdentityFederation = {
          serviceAccountID = yandex_iam_service_account.gwin.id
        }
      }
    }
  })]
}

resource "yandex_iam_workload_identity_federated_credential" "gwin" {
  service_account_id  = yandex_iam_service_account.gwin.service_account_id
  federation_id       = data.yandex_iam_workload_identity_oidc_federation.kubernetes.federation_id
  external_subject_id = "system:serviceaccount:gwin:gwin"
}
