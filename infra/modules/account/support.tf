# The people who run the product, and the one function that reads and answers
# what firms ask of them.
#
# An operator is a sign-in in this pool that is in the operators group. Nobody
# can put themselves in it: a group is changed with an administrator's call,
# which the browser's app client cannot make, and no function's role may make
# either. A sign-in is made an operator here, by the pipeline, and nowhere
# else.
#
# An operator belongs to no firm and is given no customer number. The support
# function asks the pool which groups the caller is in on every request, so a
# sign-in taken out of the group is refused from the next request on.
#
# Requests and replies are kept in the support bucket (see modules/support).
# The function's role names that bucket and its key and nothing else: it has
# no data_actions, so the customer data role does not trust it and no
# customer's table can be reached from it.

locals {
  # A function's support actions, by what each is taken on: listing is a call
  # on the bucket, writing is allowed on a reply only, and the rest is reading
  # a request or a reply.
  function_support_bucket_actions = {
    for name, fn in var.functions :
    name => sort(tolist(setintersection(toset(fn.support_actions), toset(var.support_bucket_actions))))
  }
  function_support_write_actions = {
    for name, fn in var.functions :
    name => sort(tolist(setintersection(toset(fn.support_actions), toset(var.support_write_actions))))
  }
  function_support_read_actions = {
    for name, fn in var.functions :
    name => sort(tolist(setsubtract(toset(fn.support_actions), setunion(toset(var.support_bucket_actions), toset(var.support_write_actions)))))
  }

  support_requests_arn = "${var.support.bucket_arn}/${var.support.requests_prefix}*"
  support_replies_arn  = "${var.support.bucket_arn}/${var.support.replies_prefix}*"

  # What only the function that answers requests is told.
  support_environment = {
    SUPPORT_BUCKET          = var.support.bucket_name
    SUPPORT_REQUESTS_PREFIX = var.support.requests_prefix
    SUPPORT_REPLIES_PREFIX  = var.support.replies_prefix
  }
}

resource "aws_cognito_user_group" "operators" {
  provider = aws.identity

  name         = var.operators_group
  user_pool_id = aws_cognito_user_pool.this.id
  description  = "The people who run ${var.product_name}: they read and answer what firms ask"
}

# The operator's sign-in. The address is given to the pipeline, not written in
# the repository; the pool emails it a temporary password, as it does for
# anyone a firm invites.
resource "aws_cognito_user" "operator" {
  # Whether there is one is not a secret; who it is, is.
  count    = nonsensitive(var.operator_email == "") ? 0 : 1
  provider = aws.identity

  user_pool_id = aws_cognito_user_pool.this.id
  username     = var.operator_email

  attributes = {
    email          = var.operator_email
    email_verified = "true"
  }

  desired_delivery_mediums = var.operator_delivery_mediums
}

resource "aws_cognito_user_in_group" "operator" {
  count    = nonsensitive(var.operator_email == "") ? 0 : 1
  provider = aws.identity

  user_pool_id = aws_cognito_user_pool.this.id
  group_name   = aws_cognito_user_group.operators.name
  username     = aws_cognito_user.operator[0].username
}
