terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.38"
    }
  }
}

variable "kubeconfig" {
  type = string
}

provider "kubernetes" {
  config_path    = var.kubeconfig
  config_context = var.profile
}

resource "kubernetes_namespace_v1" "atlas" {
  metadata {
    name = "atlas"
  }
}

resource "kubernetes_resource_quota_v1" "budget" {
  metadata {
    name      = "catalog-budget"
    namespace = kubernetes_namespace_v1.atlas.metadata[0].name
  }
  spec {
    hard = {
      pods               = "12"
      "requests.cpu"     = "2"
      "requests.memory"  = "2Gi"
      "requests.storage" = "3Gi"
    }
  }
}

variable "profile" {
  type    = string
  default = "atlas-devops"
}
