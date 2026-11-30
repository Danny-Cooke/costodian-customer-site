# The rules every customer's portal works to, kept in one place.
#
# The official texts the portal's assistant may quote, the legal aid rates and
# the rules a bill is drafted by are the same for every customer. They are
# published here once, as numbered releases, and each customer's portal fetches
# the release the pointer names. A portal holds no copy that can fall behind.
#
# Who may do what:
#
#   read     any account under the customers' organisational unit, and nobody
#            else; a release and the pointer, never a listing of the bucket
#   write    the pipeline's publish role, when a change to the rules has been
#            merged; nothing in a customer's account can write here
#
# What is here is public documents and public rates. It is encrypted by S3
# with S3's own keys, not a key of ours: a customer's account would otherwise
# need a grant on a key in this account to read a public text.

terraform {
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      configuration_aliases = [aws.storage]
    }
  }
}

module "naming" {
  source = "../naming"

  platform  = var.platform
  component = var.component
  types = {
    (var.component) = "bucket"
  }
  globally_unique = [var.component]
}

locals {
  tags        = { Component = var.component }
  bucket_name = module.naming.s3_names[var.component]
}

resource "aws_s3_bucket" "rules" {
  provider = aws.storage

  bucket        = local.bucket_name
  force_destroy = var.force_destroy

  tags = merge(local.tags, { Name = local.bucket_name })
}

resource "aws_s3_bucket_ownership_controls" "rules" {
  provider = aws.storage

  bucket = aws_s3_bucket.rules.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "rules" {
  provider = aws.storage

  bucket                  = aws_s3_bucket.rules.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# A release is never changed once published, and the pointer's earlier values
# are kept: what a bill was priced on can always be found again.
resource "aws_s3_bucket_versioning" "rules" {
  provider = aws.storage

  bucket = aws_s3_bucket.rules.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "rules" {
  provider = aws.storage

  bucket = aws_s3_bucket.rules.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = var.encryption_algorithm
    }
  }
}

data "aws_iam_policy_document" "rules" {
  statement {
    sid     = "CustomersAccountsReadTheRules"
    effect  = "Allow"
    actions = var.reader_actions
    resources = [
      for prefix in var.readable_prefixes : "${aws_s3_bucket.rules.arn}/${prefix}*"
    ]

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    # An account is a reader by where it sits in the organisation, not by being
    # listed: a new customer's account can read from the day it is made.
    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.reader_org_paths
    }
  }

  statement {
    sid       = "OnlyOverTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.rules.arn, "${aws_s3_bucket.rules.arn}/*"]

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

resource "aws_s3_bucket_policy" "rules" {
  provider = aws.storage

  bucket = aws_s3_bucket.rules.id
  policy = data.aws_iam_policy_document.rules.json

  depends_on = [aws_s3_bucket_public_access_block.rules]
}
