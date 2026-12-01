# Declared in every stack of this environment; the values come from
# ../platform.tfvars.json, which every stack is run with
# (-var-file=../platform.tfvars.json). JSON so that the site build tool reads
# the same file for the product's name instead of a second copy of it.

variable "product_name" {
  description = "The product's name as a person reads it. The one place it is declared; the AWS project token is derived from it, and the site build reads it from this same file."
  type        = string
}

variable "project_suffix" {
  description = "What this repository builds for the product, joined to the derived product token to make the project naming slot."
  type        = string
}

variable "platform" {
  description = "The naming slots, the partition and the Regions every module shares. No project slot: it is derived from product_name and project_suffix. The partition is declared rather than looked up, so that a script can compose an ARN from the configuration alone, with no AWS call and no credentials."
  type = object({
    prefix      = string
    environment = string
    postfix     = string
    partition   = string
    region      = string
    edge_region = string
  })
}

variable "components" {
  description = "The component token of each bounded context."
  type = object({
    web      = string
    ci       = string
    account  = string
    customer = string
    mail     = string
    rules    = string
    images   = string
    support  = string
  })
}

variable "operators_group" {
  description = "The group of the sign-in pool that holds the people who run the product. Declared with the shared values because the site build reads it too: the pages send an operator to the support page and nowhere else."
  type        = string
}

variable "groups_claim" {
  description = "The token claim the sign-in service lists a person's groups in. Declared with the shared values because the site build reads it too."
  type        = string
}

variable "versions_parameter_segment" {
  description = "The segment of the SSM parameter path holding the product's version catalogue, beside the customer path. Declared with the shared values because both stacks need it: the site stack creates the parameter, the bootstrap stack scopes the roles that may read and write it."
  type        = string
}

variable "initial_versions" {
  description = "The product versions the catalogue starts with. Terraform writes them once and then leaves the value alone: the catalogue function appends to it when a version tag is created. Declared with the shared values because the site build reads this same file."
  type        = list(string)
}

variable "customer_parameter_segment" {
  description = "The segment of the SSM parameter path holding one label per customer number. An SSM parameter name is a path, not the naming module's hyphenated form, so the path is composed in shared_locals.tf from the same slots the naming module uses and this is its last fixed segment. Declared with the shared values because both stacks need it: the site stack creates the parameters, the bootstrap stack scopes the roles that may read and write them."
  type        = string
}

variable "services" {
  description = "The AWS services the pipeline changes, one role per service. The same list keys the bootstrap stack's service_roles map and composes the role ARNs each provider in the site stack assumes."
  type        = list(string)
}

variable "site_domain" {
  description = "The domain the site is served at and sends email from, and the id of its Route 53 hosted zone in this account. The zone was made when the domain was registered, which is the one thing here not made by Terraform, so its id is declared rather than created. Declared with the shared values because both stacks need it: the site stack creates the records, the certificate and the sending identity, the bootstrap stack scopes the roles that may."
  type = object({
    name    = string
    zone_id = string
  })
}

variable "repository_suffix" {
  description = "What this repository builds, as it appears in the repository's name after the product's name: a product named \"Example Co\" with the suffix \"customer-site\" lives in the repository \"example-co-customer-site\"."
  type        = string
}

variable "managed_by" {
  description = "What manages these resources. Used as a tag."
  type        = string
}

variable "owner" {
  description = "Who owns these resources. Used as a tag."
  type        = string
}

variable "rules_layout" {
  description = "How the rules bucket is laid out: the folder the releases are in, the folder the pointers are in, and the name of a release's list of its own files. Declared with the shared values because tools/rules.py reads the same declaration to lay a release out, and the site stack lets the customers' accounts read those two folders and nothing else."
  type = object({
    releases_prefix = string
    pointers_prefix = string
    manifest        = string
  })
}

variable "images" {
  description = "The container images built here and run in every customer's account, by what each is for."
  type = object({
    converter = string
  })
}

variable "image_approved_tag" {
  description = "The tag that names the image which passed its scans. A customer's account runs the image this tag is on."
  type        = string
}
