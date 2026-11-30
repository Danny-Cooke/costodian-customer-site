variable "platform" {
  description = "The platform object: the slots and values every module shares."
  type = object({
    prefix        = string
    project       = string
    environment   = string
    postfix       = string
    region        = string
    edge_region   = string
    account_id    = string
    partition     = string
    unique_suffix = string
    tags          = map(string)
  })
}

variable "component" {
  description = "The component token of the rules store."
  type        = string
}

variable "reader_org_paths" {
  description = "The organisation paths whose accounts may read the rules: the customers' organisational unit, written as AWS writes a path (o-…/r-…/ou-…/*), or with the units above it left open (o-…/*/ou-…/*)."
  type        = list(string)

  validation {
    condition     = length(var.reader_org_paths) > 0 && alltrue([for path in var.reader_org_paths : can(regex("^o-[a-z0-9]+/(r-[a-z0-9]+|\\*)/(.*/)?ou-[a-z0-9-]+/\\*$", path))])
    error_message = "Each reader path must name an organisation and end at an organisational unit: o-…/r-…/ou-…/* or o-…/*/ou-…/*. A whole organisation or no path at all is not accepted."
  }
}

variable "reader_actions" {
  description = "What a customer's account may do with a release or the pointer."
  type        = list(string)
}

variable "readable_prefixes" {
  description = "The folders of the bucket a customer's account may read from: the releases and the pointers."
  type        = list(string)
}

variable "encryption_algorithm" {
  description = "How S3 encrypts what is kept here. S3's own keys: the content is public and is read from other accounts."
  type        = string
}

variable "force_destroy" {
  description = "Whether Terraform may empty the rules bucket to delete it. Only the destroy path sets it."
  type        = bool
  default     = false
}
