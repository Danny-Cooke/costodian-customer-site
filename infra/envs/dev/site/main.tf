# The customer site, one environment, one account.

module "web" {
  source = "../../../modules/web"

  providers = {
    aws.storage = aws.storage
    aws.cdn     = aws.cdn
    aws.edge    = aws.edge

    aws.certificates = aws.certificates
    aws.dns          = aws.dns
  }

  platform  = local.platform
  component = var.components.web

  force_destroy           = var.web_bucket_force_destroy
  index_document          = var.index_document
  not_found_document      = var.not_found_document
  not_found_error_codes   = var.not_found_error_codes
  not_found_response_code = var.not_found_response_code
  price_class             = var.cloudfront_price_class
  cache_policy_name       = var.cloudfront_cache_policy_name
  allowed_methods         = var.cloudfront_allowed_methods
  cached_methods          = var.cloudfront_cached_methods
  content_security_policy = local.content_security_policy
  permissions_policy      = local.permissions_policy
  waf_managed_rule_groups = var.waf_managed_rule_groups
  waf_rate_limit          = var.waf_rate_limit
  waf_rate_rule_priority  = var.waf_rate_rule_priority

  # The site's own name. The name and its zone are shared values, because the
  # bootstrap stack scopes the dns role to that zone.
  domain = merge(var.site_domain, {
    alternate_hosts          = var.site_alternate_hosts
    minimum_protocol_version = var.site_minimum_protocol_version
  })

  # The API is served on the site's own origin, so the browser needs no CORS
  # and the token never crosses an origin.
  api_origin = {
    domain_name  = module.account.api_domain_name
    path_pattern = var.api_path_pattern
  }
}

# Mail for the site's domain: the sending identity, and somewhere for mail to
# the domain to arrive.
module "mail" {
  source = "../../../modules/mail"

  providers = {
    aws.email         = aws.email
    aws.dns           = aws.dns
    aws.keys          = aws.keys
    aws.storage       = aws.storage
    aws.notifications = aws.notifications
  }

  platform  = local.platform
  component = var.components.mail

  domain            = var.site_domain
  forward_to        = var.mail_forward_to
  dmarc_record      = var.mail_dmarc_record
  spf_record        = var.mail_spf_record
  retention_days    = var.mail_retention_days
  key_admin_actions = var.key_admin_actions
  force_destroy     = var.web_bucket_force_destroy
}

# The rules every customer's portal works to: the official texts, the legal aid
# rates and the rules a bill is drafted by, published as releases and read by
# the customers' accounts.
module "rules" {
  source = "../../../modules/rules"

  providers = {
    aws.storage = aws.storage
  }

  platform  = local.platform
  component = var.components.rules

  reader_org_paths     = var.rules_reader_org_paths
  reader_actions       = var.rules_reader_actions
  readable_prefixes    = [var.rules_layout.releases_prefix, var.rules_layout.pointers_prefix]
  encryption_algorithm = var.rules_encryption_algorithm
  force_destroy        = var.web_bucket_force_destroy
}

# The container images every customer's portal runs, built by the pipeline and
# run from here by the customers' accounts.
module "images" {
  source = "../../../modules/images"

  providers = {
    aws.storage = aws.storage
  }

  platform  = local.platform
  component = var.components.images
  images    = values(var.images)

  puller_org_paths       = var.image_puller_org_paths
  puller_actions         = var.image_puller_actions
  service_puller_actions = var.image_service_puller_actions
  puller_service         = var.image_puller_service
  tag_mutability         = var.image_tag_mutability
  scan_on_push           = var.image_scan_on_push
  images_kept            = var.images_kept
  force_delete           = var.web_bucket_force_destroy
}

# What firms ask of the people who run the product, and what they are
# answered: written by each customer's account under its own number, read and
# answered by the support function.
module "support" {
  source = "../../../modules/support"

  providers = {
    aws.storage = aws.storage
    aws.keys    = aws.keys
  }

  platform  = local.platform
  component = var.components.support

  customer_org_paths       = var.support_customer_org_paths
  layout                   = var.support_layout
  customer_request_actions = var.support_customer_request_actions
  customer_reply_actions   = var.support_customer_reply_actions
  customer_list_actions    = var.support_bucket_actions
  encryption_algorithm     = var.support_encryption_algorithm
  key_admin_actions        = var.key_admin_actions
  key_use_actions          = var.support_key_actions
  force_destroy            = var.web_bucket_force_destroy
}

module "account" {
  source = "../../../modules/account"

  providers = {
    aws.keys       = aws.keys
    aws.data       = aws.data
    aws.identity   = aws.identity
    aws.parameters = aws.parameters
    aws.compute    = aws.compute
    aws.access     = aws.access
  }

  platform           = local.platform
  component          = var.components.account
  customer_component = var.components.customer

  # The invitation email tells a new member where to sign in, which is the
  # site's own address. The pool therefore waits on the distribution, which
  # waits on the API's address above; the pool is not an input to the API, so
  # the three order themselves and there is no cycle.
  product_name = var.product_name
  site_url     = module.web.site_url

  # Off until AWS has let this account send to anyone: until then SES delivers
  # only to addresses it has verified, and nobody could sign up.
  email_sender = var.site_sender.enabled ? {
    identity_arn = module.mail.identity_arn
    from         = "${var.product_name} <${var.site_sender.local_part}@${var.site_domain.name}>"
  } : null

  function_permissions_boundary_arn = local.function_permissions_boundary_arn

  key_admin_actions    = var.key_admin_actions
  key_dynamodb_actions = var.key_dynamodb_actions
  key_logs_actions     = var.key_logs_actions

  table_deletion_protection = var.table_deletion_protection

  # The customer pool: one table, one key and one label per number. The path is
  # composed in shared_locals.tf, so the bootstrap stack scopes its roles to the
  # same one.
  customer_parameter_path            = local.customer_parameter_path
  customer_number_digits             = var.customer_number_digits
  customer_spares                    = var.customer_spares
  customer_free_status               = var.customer_free_status
  customer_parameter_fields          = var.customer_parameter_fields
  customer_parameter_path_actions    = var.customer_parameter_path_actions
  customer_table_deletion_protection = var.customer_table_deletion_protection
  removed_customer_numbers           = var.removed_customer_numbers
  unprotected_customer_numbers       = var.unprotected_customer_numbers
  customer_data_table_actions        = var.customer_data_table_actions
  customer_data_key_actions          = var.customer_data_key_actions
  registry_key_actions               = var.registry_key_actions

  # The product's version catalogue: one parameter, and the rule that appends to
  # it when a version tag is created. Its name is composed in shared_locals.tf,
  # so the bootstrap stack scopes its roles to the same one.
  versions_parameter_name    = local.versions_parameter_name
  initial_versions           = var.initial_versions
  version_tag_pattern        = var.version_tag_pattern
  version_source_repository  = var.version_source_repository
  version_source_event       = var.version_source_event
  version_catalogue_function = var.version_catalogue_function

  customer_attribute_name       = var.customer_attribute_name
  customer_attribute_min_length = var.customer_attribute_min_length
  client_read_attributes        = var.client_read_attributes
  client_write_attributes       = var.client_write_attributes

  username_attributes           = var.username_attributes
  auto_verified_attributes      = var.auto_verified_attributes
  allow_admin_create_user_only  = var.allow_admin_create_user_only
  password_minimum_length       = var.password_minimum_length
  password_require_uppercase    = var.password_require_uppercase
  password_require_lowercase    = var.password_require_lowercase
  password_require_numbers      = var.password_require_numbers
  password_require_symbols      = var.password_require_symbols
  mfa_configuration             = var.mfa_configuration
  user_pool_deletion_protection = var.user_pool_deletion_protection
  client_auth_flows             = var.client_auth_flows
  token_validity                = var.token_validity
  token_validity_units          = var.token_validity_units

  temporary_password_validity_days = var.temporary_password_validity_days
  invite_message_template          = var.invite_message_template
  verification_message_template    = var.verification_message_template
  required_message_placeholders    = var.required_message_placeholders

  # The people who run the product, and where what firms ask them is kept.
  operators_group = var.operators_group
  groups_claim    = var.groups_claim
  operator_email  = var.operator_email
  support = {
    bucket_name     = module.support.bucket_name
    bucket_arn      = module.support.bucket_arn
    key_arn         = module.support.key_arn
    requests_prefix = var.support_layout.requests_prefix
    replies_prefix  = var.support_layout.replies_prefix
  }
  support_bucket_actions = var.support_bucket_actions
  support_write_actions  = var.support_write_actions
  support_key_actions    = var.support_key_actions

  functions              = var.functions
  package_dir            = var.package_dir
  lambda_runtime         = var.lambda_runtime
  lambda_memory_mb       = var.lambda_memory_mb
  lambda_timeout_seconds = var.lambda_timeout_seconds
  log_retention_days     = var.log_retention_days
  log_write_actions      = var.log_write_actions

  api_throttling              = var.api_throttling
  api_access_log_fields       = var.api_access_log_fields
  authorizer_identity_sources = var.authorizer_identity_sources
  integration_timeout_ms      = var.integration_timeout_ms
}

locals {
  # Each directive is a map entry in tfvars; the header is composed here.
  content_security_policy = join("; ", [
    for directive, sources in local.csp_directives : "${directive} ${join(" ", sources)}"
  ])

  # The browser signs in against Cognito directly, so that one origin is added
  # to connect-src. It is composed from the Region, not written in tfvars.
  cognito_origin = format(var.cognito_endpoint_template, var.platform.region)

  csp_directives = merge(var.content_security_policy, {
    (var.csp_connect_directive) = concat(
      lookup(var.content_security_policy, var.csp_connect_directive, []),
      [local.cognito_origin],
    )
  })

  permissions_policy = join(", ", [for feature in var.permissions_policy_denied : "${feature}=()"])
}
