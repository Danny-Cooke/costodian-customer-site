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
  description = "The component token of the image store."
  type        = string
}

variable "images" {
  description = "The images kept here, by name. Each has a repository of its own."
  type        = list(string)
}

variable "puller_org_paths" {
  description = "The organisation paths whose accounts may run the images: the customers' organisational unit, written as AWS writes a path (o-…/r-…/ou-…/*), or with the units above it left open (o-…/*/ou-…/*)."
  type        = list(string)

  validation {
    condition     = length(var.puller_org_paths) > 0 && alltrue([for path in var.puller_org_paths : can(regex("^o-[a-z0-9]+/(r-[a-z0-9]+|\\*)/(.*/)?ou-[a-z0-9-]+/\\*$", path))])
    error_message = "Each path must name an organisation and end at an organisational unit: o-…/r-…/ou-…/* or o-…/*/ou-…/*. A whole organisation or no path at all is not accepted."
  }
}

variable "puller_actions" {
  description = "What a role in a customer's account may do with an image: fetch it, and look up which image a tag names."
  type        = list(string)
}

variable "service_puller_actions" {
  description = "What Lambda may do with an image on behalf of a customer's account."
  type        = list(string)
}

variable "puller_service" {
  description = "The service that fetches an image to run it."
  type        = string
}

variable "tag_mutability" {
  description = "Whether a tag may be moved from one image to another. The approved tag is moved, so this is MUTABLE."
  type        = string
}

variable "scan_on_push" {
  description = "Whether each image is scanned for known vulnerabilities when it is pushed."
  type        = bool
}

variable "images_kept" {
  description = "How many images a repository keeps before the oldest are removed."
  type        = number
}

variable "force_delete" {
  description = "Whether a repository that still holds images may be destroyed with the stack."
  type        = bool
}
