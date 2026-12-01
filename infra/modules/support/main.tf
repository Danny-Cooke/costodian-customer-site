# What firms ask of the people who run the product, kept in one place.
#
# A firm's portal lets a person report a problem or ask for a feature. The
# request is kept in the firm's own account, and a copy is put here so that the
# people who run the product can read every firm's requests in one list and
# answer them. The answer is written here too, and the firm's portal fetches
# it.
#
# Who may do what:
#
#   a customer's account   write a request under its own account number, read
#                          and list the replies under its own account number,
#                          and nothing under any other
#   the support function   read every request, write a reply
#
# A customer's account is recognised by where it sits in the organisation, and
# the folder it may use is its own account number, which AWS fills in from the
# caller: no account can name another's.
#
# What is here is what people wrote in their own words. It is encrypted with a
# key of ours, which a customer's account may use only through S3.

terraform {
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      configuration_aliases = [aws.storage, aws.keys]
    }
  }
}

module "naming" {
  source = "../naming"

  platform  = var.platform
  component = var.component
  types = {
    (var.component) = "bucket"
    key             = "kms_key"
    alias           = "kms_alias"
  }
  globally_unique = [var.component]
}

locals {
  tags        = { Component = var.component }
  bucket_name = module.naming.s3_names[var.component]
  via_s3      = format(var.s3_via_service, var.platform.region)

  # The caller's own account number, as AWS writes the variable in a policy.
  own_account = "$${aws:PrincipalAccount}"
}

# ------------------------------------------------------------------ the key

data "aws_iam_policy_document" "key" {
  provider = aws.keys

  # A key policy's resource is always "*", meaning the key it is attached to.
  statement {
    sid       = "AdministeredByThisAccount"
    effect    = "Allow"
    actions   = var.key_admin_actions
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["arn:${var.platform.partition}:iam::${var.platform.account_id}:root"]
    }
  }

  # Not "anyone": a principal of this account, and only when S3 is making the
  # call on its behalf. Which principal may reach the bucket is its own policy.
  statement {
    sid       = "UsedThroughS3ByThisAccount"
    effect    = "Allow"
    actions   = var.key_use_actions
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = [local.via_s3]
    }

    condition {
      test     = "StringEquals"
      variable = "kms:CallerAccount"
      values   = [var.platform.account_id]
    }
  }

  # A customer's account, and only when S3 is making the call on its behalf.
  # What S3 lets that account reach is the bucket's policy below.
  statement {
    sid       = "UsedThroughS3ByCustomersAccounts"
    effect    = "Allow"
    actions   = var.key_use_actions
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = [local.via_s3]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.customer_org_paths
    }
  }
}

resource "aws_kms_key" "support" {
  provider = aws.keys

  description             = "Requests for help kept in ${local.bucket_name}"
  enable_key_rotation     = var.key_rotation_enabled
  deletion_window_in_days = var.key_deletion_window_days
  policy                  = data.aws_iam_policy_document.key.json

  tags = merge(local.tags, { Name = module.naming.names["key"] })
}

resource "aws_kms_alias" "support" {
  provider = aws.keys

  name          = "${var.key_alias_prefix}${module.naming.names["alias"]}"
  target_key_id = aws_kms_key.support.key_id
}

# --------------------------------------------------------------- the bucket

resource "aws_s3_bucket" "support" {
  provider = aws.storage

  bucket        = local.bucket_name
  force_destroy = var.force_destroy

  tags = merge(local.tags, { Name = local.bucket_name })
}

resource "aws_s3_bucket_ownership_controls" "support" {
  provider = aws.storage

  bucket = aws_s3_bucket.support.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "support" {
  provider = aws.storage

  bucket                  = aws_s3_bucket.support.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# What was said is kept as it was said: an earlier copy of a request or a
# reply can always be found again.
resource "aws_s3_bucket_versioning" "support" {
  provider = aws.storage

  bucket = aws_s3_bucket.support.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "support" {
  provider = aws.storage

  bucket = aws_s3_bucket.support.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = var.encryption_algorithm
      kms_master_key_id = aws_kms_key.support.arn
    }
  }
}

data "aws_iam_policy_document" "support" {
  statement {
    sid       = "ACustomersAccountWritesItsOwnRequests"
    effect    = "Allow"
    actions   = var.customer_request_actions
    resources = ["${aws_s3_bucket.support.arn}/${var.layout.requests_prefix}${local.own_account}/*"]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.customer_org_paths
    }
  }

  statement {
    sid       = "ACustomersAccountReadsItsOwnReplies"
    effect    = "Allow"
    actions   = var.customer_reply_actions
    resources = ["${aws_s3_bucket.support.arn}/${var.layout.replies_prefix}${local.own_account}/*"]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.customer_org_paths
    }
  }

  # Listing is a call on the bucket, so it is narrowed by the folder asked for.
  statement {
    sid       = "ACustomersAccountListsItsOwnReplies"
    effect    = "Allow"
    actions   = var.customer_list_actions
    resources = [aws_s3_bucket.support.arn]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.customer_org_paths
    }

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${var.layout.replies_prefix}${local.own_account}/*"]
    }
  }

  statement {
    sid       = "OnlyOverTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.support.arn, "${aws_s3_bucket.support.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "support" {
  provider = aws.storage

  bucket = aws_s3_bucket.support.id
  policy = data.aws_iam_policy_document.support.json

  depends_on = [aws_s3_bucket_public_access_block.support]
}
