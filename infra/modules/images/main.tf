# The container images every customer's portal runs, kept in one place.
#
# An image is built once, by the pipeline, and published here. Each customer's
# account runs it from here: no account holds a copy that can fall behind, and
# a new image reaches every customer without their accounts being rebuilt. The
# approved tag names the image that passed its scans; a customer's account
# follows that tag.
#
# Who may do what:
#
#   pull     any account under the customers' organisational unit, and Lambda
#            on behalf of one, and nobody else
#   push     the pipeline's publish role; nothing in a customer's account can
#            write here
#
# An image holds no customer's data and no credentials.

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
  types     = {}
}

locals {
  tags = { Component = var.component }
  # One repository for each image, named for the component and the image.
  names = { for image in var.images : image => "${module.naming.base}-${image}" }
}

resource "aws_ecr_repository" "image" {
  for_each = local.names
  provider = aws.storage

  name = each.value
  # The approved tag moves from one image to the next, so tags can be moved.
  image_tag_mutability = var.tag_mutability
  force_delete         = var.force_delete

  image_scanning_configuration {
    scan_on_push = var.scan_on_push
  }

  tags = merge(local.tags, { Name = each.value })
}

# Images that are no longer the approved one are kept for a while, so that a
# customer's function still on one can start, and then removed.
resource "aws_ecr_lifecycle_policy" "image" {
  for_each = local.names
  provider = aws.storage

  repository = aws_ecr_repository.image[each.key].name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the newest images and remove the rest"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = var.images_kept
      }
      action = { type = "expire" }
    }]
  })
}

data "aws_iam_policy_document" "pull" {
  # A role in a customer's account: the one that creates the function, and the
  # one that moves it to a newer image.
  statement {
    sid     = "PulledByTheCustomersAccounts"
    effect  = "Allow"
    actions = var.puller_actions

    principals {
      type        = "AWS"
      identifiers = ["*"]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:PrincipalOrgPaths"
      values   = var.puller_org_paths
    }
  }

  # Lambda itself, fetching the image for a function in a customer's account.
  statement {
    sid     = "PulledByLambdaForTheCustomersAccounts"
    effect  = "Allow"
    actions = var.service_puller_actions

    principals {
      type        = "Service"
      identifiers = [var.puller_service]
    }

    condition {
      test     = "ForAnyValue:StringLike"
      variable = "aws:SourceOrgPaths"
      values   = var.puller_org_paths
    }
  }
}

resource "aws_ecr_repository_policy" "image" {
  for_each = local.names
  provider = aws.storage

  repository = aws_ecr_repository.image[each.key].name
  policy     = data.aws_iam_policy_document.pull.json
}
