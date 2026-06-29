variable "project-name" {
  type    = string
  default = "ds-2607"
}

variable "common-labels" {
  type = map(string)
  default = {
    "managed-by" : "terraform"
  }
}
