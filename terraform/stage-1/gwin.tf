resource "helm_release" "gwin" {
  name             = "gwin"
  chart            = "oci://cr.yandex/yc-marketplace/yandex-cloud/gwin/gwin-chart"
  version          = "v1.4.0"
  namespace        = "gwin"
  create_namespace = true

  values = [yamlencode({
    controller = {
      folderId = "<идентификатор_каталога>"
      ycServiceAccount = {
        workloadIdentityFederation = {
          serviceAccountID = "<идентификатор_сервисного_аккаунта_IAM>"
        }
      }
    }
  })]

  depends_on = [yandex_kubernetes_node_group.standard]
}
