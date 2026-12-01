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
  description = "The component token of the support store."
  type        = string
}

variable "customer_org_paths" {
  description = "The organisation paths whose accounts may write requests and read replies: the customers' organisational unit, written as AWS writes a path (o-…/r-…/ou-…/*), or with the units above it left open (o-…/*/ou-…/*)."
  type        = list(string)

  validation {
    condition     = length(var.customer_org_paths) > 0 && alltrue([for path in var.customer_org_paths : can(regex("^o-[a-z0-9]+/(r-[a-z0-9]+|\\*)/(.*/)?ou-[a-z0-9-]+/\\*$", path))])
    error_message = "Each path must name an organisation and end at an organisational unit: o-…/r-…/ou-…/* or o-…/*/ou-…/*. A whole organisation or no path at all is not accepted."
  }
}

variable "layout" {
  description = "The two folders of the bucket: what firms ask, and what they are answered. Under each, one folder per customer account number."
  type = object({
    requests_prefix = string
    replies_prefix  = string
  })
}

variable "customer_request_actions" {
  description = "What a customer's account may do with a request of its own."
  type        = list(string)
}

variable "customer_reply_actions" {
  description = "What a customer's account may do with a reply to it."
  type        = list(string)
}

variable "customer_list_actions" {
  description = "What a customer's account may do on the bucket, within its own folder of replies."
  type        = list(string)
}

variable "encryption_algorithm" {
  description = "How S3 encrypts what is kept here: with the key made here."
  type        = string
}

variable "key_admin_actions" {
  description = "The KMS actions the account root may take on the key. Listed, because a key policy here holds no wildcard."
  type        = list(string)
}

variable "key_use_actions" {
  description = "What a principal may do with the key, and only through S3."
  type        = list(string)
}

variable "s3_via_service" {
  description = "The kms:ViaService value for S3. %s is the Region."
  type        = string
  default     = "s3.%s.amazonaws.com"
}

variable "key_alias_prefix" {
  description = "KMS requires every alias to begin with this."
  type        = string
  default     = "alias/"
}

variable "key_rotation_enabled" {
  description = "Whether KMS rotates the key each year."
  type        = bool
  default     = true
}

variable "key_deletion_window_days" {
  description = "How long KMS waits before a key scheduled for deletion is gone."
  type        = number
  default     = 30
}

variable "force_destroy" {
  description = "Whether Terraform may empty the bucket to delete it. Only the destroy path sets it."
  type        = bool
  default     = false
}
